"""Deepgram Nova-2 real-time streaming STT adapter."""
import asyncio
import json
import logging
import time
from collections.abc import AsyncIterator
from typing import Any

from voice_engine.config import get_voice_settings
from voice_engine.exceptions import STTError
from voice_engine.providers.stt.base import STTTranscriptEvent

logger = logging.getLogger(__name__)


class DeepgramSTTProvider:
    def __init__(self, api_key: str | None = None) -> None:
        settings = get_voice_settings()
        self._api_key = (api_key or settings.deepgram_api_key or "").strip()

    @property
    def name(self) -> str:
        return "DEEPGRAM"

    @property
    def is_configured(self) -> bool:
        return bool(self._api_key)

    @property
    def is_sandbox(self) -> bool:
        return False

    async def stream_transcribe(
        self,
        audio_chunks: AsyncIterator[bytes],
        *,
        sample_rate_hz: int = 8000,
        language: str = "en",
    ) -> AsyncIterator[STTTranscriptEvent]:
        if not self.is_configured:
            raise STTError("Deepgram API key is not configured")

        try:
            import websockets
        except ImportError as exc:
            raise STTError("websockets package is required for Deepgram streaming") from exc

        dg_lang = "hi" if language == "hi" else "en-IN" if language == "hinglish" else "en-US"
        url = (
            f"wss://api.deepgram.com/v1/listen?model=nova-2&language={dg_lang}"
            f"&encoding=mulaw&sample_rate={sample_rate_hz}&interim_results=true"
            f"&endpointing=300&vad_events=true"
        )
        headers = {"Authorization": f"Token {self._api_key}"}

        async with websockets.connect(url, additional_headers=headers) as ws:
            start_ts = time.monotonic()

            async def _sender() -> None:
                async for chunk in audio_chunks:
                    if chunk:
                        await ws.send(chunk)
                await ws.send(json.dumps({"type": "CloseStream"}))

            sender_task = asyncio.create_task(_sender())
            try:
                async for raw_msg in ws:
                    data = json.loads(raw_msg)
                    if data.get("type") != "Results":
                        continue
                    channel = data.get("channel") or {}
                    alternatives = channel.get("alternatives") or []
                    if not alternatives:
                        continue
                    transcript = (alternatives[0].get("transcript") or "").strip()
                    if not transcript:
                        continue
                    yield STTTranscriptEvent(
                        text=transcript,
                        is_final=bool(data.get("is_final", False)),
                        speech_final=bool(data.get("speech_final", False)),
                        language=language,
                        confidence=float(alternatives[0].get("confidence", 0.9)),
                        latency_ms=(time.monotonic() - start_ts) * 1000.0,
                    )
                    start_ts = time.monotonic()
            finally:
                sender_task.cancel()

    async def health_check(self) -> dict[str, Any]:
        return {
            "provider": "DEEPGRAM",
            "status": "configured" if self.is_configured else "unconfigured",
            "is_sandbox": False,
        }
