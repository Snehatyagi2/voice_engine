"""Streaming TTS provider protocol."""
from collections.abc import AsyncIterator
from typing import Any, Protocol

from pydantic import BaseModel


class TTSAudioChunk(BaseModel):
    audio_bytes: bytes
    sample_rate_hz: int = 8000
    encoding: str = "mulaw"
    is_final: bool = False
    ttfb_ms: float | None = None


class StreamingTTSProvider(Protocol):
    @property
    def name(self) -> str: ...

    @property
    def is_configured(self) -> bool: ...

    @property
    def is_sandbox(self) -> bool: ...

    async def stream_synthesize(
        self,
        text: str,
        *,
        voice_id: str,
        language: str = "en",
        speaking_pace: float = 1.0,
    ) -> AsyncIterator[TTSAudioChunk]: ...

    async def health_check(self) -> dict[str, Any]: ...
