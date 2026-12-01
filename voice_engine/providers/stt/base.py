"""Streaming STT provider protocol."""
from collections.abc import AsyncIterator
from typing import Any, Protocol

from pydantic import BaseModel


class STTTranscriptEvent(BaseModel):
    text: str
    is_final: bool = False
    speech_final: bool = False
    language: str = "en"
    confidence: float = 1.0
    latency_ms: float | None = None


class StreamingSTTProvider(Protocol):
    @property
    def name(self) -> str: ...

    @property
    def is_configured(self) -> bool: ...

    @property
    def is_sandbox(self) -> bool: ...

    async def stream_transcribe(
        self,
        audio_chunks: AsyncIterator[bytes],
        *,
        sample_rate_hz: int = 8000,
        language: str = "en",
    ) -> AsyncIterator[STTTranscriptEvent]: ...

    async def health_check(self) -> dict[str, Any]: ...
