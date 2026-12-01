"""Real-time bidirectional voice call orchestration pipeline with barge-in support."""
import asyncio
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

from voice_engine.conversation.dialogue_manager import DialogueManager
from voice_engine.observability.metrics import CallLatencyMetrics, log_voice_event
from voice_engine.orchestration.vad import EnergyVAD
from voice_engine.providers.llm.base import StreamingLLMProvider
from voice_engine.providers.stt.base import StreamingSTTProvider
from voice_engine.providers.tts.base import StreamingTTSProvider
from voice_engine.retrieval.rag_engine import KnowledgeRetriever
from voice_engine.sessions.models import CallSessionState, CallStatus, TranscriptSegment
from voice_engine.sessions.session_manager import CallSessionManager


class VoiceCallPipeline:
    """Coordinates STT -> Retrieval -> Dialogue -> LLM -> TTS -> Outbound Audio with barge-in."""

    def __init__(
        self,
        *,
        session_manager: CallSessionManager,
        session: CallSessionState,
        dialogue: DialogueManager,
        stt: StreamingSTTProvider,
        llm: StreamingLLMProvider,
        tts: StreamingTTSProvider,
        retriever: KnowledgeRetriever | None = None,
        vad: EnergyVAD | None = None,
        on_opt_out: Callable[[CallSessionState], Awaitable[None]] | None = None,
    ) -> None:
        self.session_manager = session_manager
        self.session = session
        self.dialogue = dialogue
        self.stt = stt
        self.llm = llm
        self.tts = tts
        self.retriever = retriever
        self.vad = vad or EnergyVAD()
        self.on_opt_out = on_opt_out
        self.metrics = CallLatencyMetrics()
        self._tts_cancel_event = asyncio.Event()

    def trigger_barge_in(self) -> None:
        """Cancel active TTS playback immediately when prospect starts speaking."""
        if not self._tts_cancel_event.is_set():
            self._tts_cancel_event.set()
            self.metrics.barge_in_count += 1
            log_voice_event(
                "barge_in_triggered",
                organization_id=self.session.organization_id,
                call_session_id=self.session.call_session_id,
                correlation_id=self.session.correlation_id,
            )

    async def process_turn(self, user_utterance: str) -> list[bytes]:
        """Process a single finalized user utterance through RAG, LLM, and TTS."""
        turn_start = time.monotonic()
        self._tts_cancel_event.clear()

        self.session_manager.append_transcript(
            self.session.organization_id,
            self.session.call_session_id,
            TranscriptSegment(
                speaker="PROSPECT",
                text=user_utterance,
                language=self.dialogue.state.active_language,
            ),
        )

        # Immediate opt-out check
        if self.dialogue.detect_opt_out(user_utterance):
            self.session_manager.mark_opted_out(self.session.organization_id, self.session.call_session_id)
            if self.on_opt_out:
                await self.on_opt_out(self.session)

        retrieved: list[dict[str, Any]] = []
        if self.retriever is not None:
            chunks = self.retriever.retrieve(self.session.organization_id, user_utterance)
            retrieved = [{"source_id": c.source_id, "content": c.content} for c in chunks]

        messages = self.dialogue.build_messages_for_turn(user_utterance, retrieved_knowledge=retrieved)

        audio_outputs: list[bytes] = []
        full_reply_parts: list[str] = []
        llm_ttft: float | None = None
        tts_ttfb: float | None = None

        async for llm_chunk in self.llm.stream_response(messages):
            if self._tts_cancel_event.is_set():
                break
            if llm_chunk.ttft_ms is not None and llm_ttft is None:
                llm_ttft = llm_chunk.ttft_ms
            full_reply_parts.append(llm_chunk.text)

            async for tts_chunk in self.tts.stream_synthesize(
                llm_chunk.text,
                voice_id=self.dialogue.agent.identity.voice_id,
                language=self.dialogue.state.active_language,
                speaking_pace=self.dialogue.agent.identity.speaking_pace,
            ):
                if self._tts_cancel_event.is_set():
                    break
                if tts_chunk.ttfb_ms is not None and tts_ttfb is None:
                    tts_ttfb = tts_chunk.ttfb_ms
                if tts_chunk.audio_bytes:
                    audio_outputs.append(tts_chunk.audio_bytes)

        reply_text = " ".join(full_reply_parts).strip()
        if reply_text:
            self.dialogue.record_assistant_reply(reply_text)
            self.session_manager.append_transcript(
                self.session.organization_id,
                self.session.call_session_id,
                TranscriptSegment(
                    speaker="AGENT",
                    text=reply_text,
                    language=self.dialogue.state.active_language,
                ),
            )

        total_ttfa = (time.monotonic() - turn_start) * 1000.0
        self.metrics.record_turn(llm_ttft=llm_ttft, tts_ttfb=tts_ttfb, total_ttfa=total_ttfa)

        if self.dialogue.detect_opt_out(user_utterance):
            self.session_manager.transition(
                self.session.organization_id,
                self.session.call_session_id,
                CallStatus.COMPLETED,
            )

        return audio_outputs

    async def run_stream(self, inbound_audio: AsyncIterator[bytes]) -> AsyncIterator[bytes]:
        """Stream inbound audio through STT and yield synthesized outbound audio frames."""
        greeting = self.dialogue.opening_greeting()
        self.session_manager.append_transcript(
            self.session.organization_id,
            self.session.call_session_id,
            TranscriptSegment(speaker="AGENT", text=greeting, language=self.dialogue.state.active_language),
        )
        async for chunk in self.tts.stream_synthesize(
            greeting,
            voice_id=self.dialogue.agent.identity.voice_id,
            language=self.dialogue.state.active_language,
        ):
            if chunk.audio_bytes:
                yield chunk.audio_bytes

        async def _vad_tap() -> AsyncIterator[bytes]:
            async for frame in inbound_audio:
                if self.vad.is_speech(frame):
                    self.trigger_barge_in()
                yield frame

        async for stt_event in self.stt.stream_transcribe(
            _vad_tap(),
            language=self.dialogue.state.active_language,
        ):
            if stt_event.speech_final and stt_event.text:
                out_frames = await self.process_turn(stt_event.text)
                for frame in out_frames:
                    yield frame
