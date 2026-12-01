"""Sandbox TTS provider for deterministic audio simulation."""
from collections.abc import AsyncIterator
from typing import Any

from voice_engine.providers.tts.base import TTSAudioChunk


class SandboxTTSProvider:
    @property
    def name(self) -> str:
        return "SANDBOX"

    @property
    def is_configured(self) -> bool:
        return True

    @property
    def is_sandbox(self) -> bool:
        return True

    async def stream_synthesize(
        self,
        text: str,
        *,
        voice_id: str,
        language: str = "en",
        speaking_pace: float = 1.0,
    ) -> AsyncIterator[TTSAudioChunk]:
        encoded = f"AUDIO[{voice_id}|{language}]:{text}".encode("utf-8")
        yield TTSAudioChunk(
            audio_bytes=encoded,
            sample_rate_hz=8000,
            encoding="sandbox-pcm",
            is_final=True,
            ttfb_ms=12.0,
        )

    async def health_check(self) -> dict[str, Any]:
        return {"provider": "SANDBOX", "status": "healthy", "is_sandbox": True}
