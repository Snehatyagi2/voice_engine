"""Sandbox STT provider for local & CI voice pipeline tests."""
from collections.abc import AsyncIterator
from typing import Any

from voice_engine.providers.stt.base import STTTranscriptEvent


class SandboxSTTProvider:
    @property
    def name(self) -> str:
        return "SANDBOX"

    @property
    def is_configured(self) -> bool:
        return True

    @property
    def is_sandbox(self) -> bool:
        return True

    async def stream_transcribe(
        self,
        audio_chunks: AsyncIterator[bytes],
        *,
        sample_rate_hz: int = 8000,
        language: str = "en",
    ) -> AsyncIterator[STTTranscriptEvent]:
        async for chunk in audio_chunks:
            if not chunk:
                continue
            # Sandbox convention: UTF-8 text frames prefixed with b"TEXT:" simulate spoken utterances
            if chunk.startswith(b"TEXT:"):
                spoken = chunk[5:].decode("utf-8", errors="ignore").strip()
                if spoken:
                    yield STTTranscriptEvent(
                        text=spoken,
                        is_final=True,
                        speech_final=True,
                        language=language,
                        confidence=0.99,
                        latency_ms=15.0,
                    )

    async def health_check(self) -> dict[str, Any]:
        return {"provider": "SANDBOX", "status": "healthy", "is_sandbox": True}
