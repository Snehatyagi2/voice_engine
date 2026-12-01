"""Cartesia Sonic ultra-low-latency streaming TTS adapter."""
import base64
import json
import time
from collections.abc import AsyncIterator
from typing import Any

from voice_engine.config import get_voice_settings
from voice_engine.exceptions import TTSError
from voice_engine.providers.tts.base import TTSAudioChunk


class CartesiaTTSProvider:
    def __init__(self, api_key: str | None = None) -> None:
        settings = get_voice_settings()
        self._api_key = (api_key or settings.cartesia_api_key or "").strip()

    @property
    def name(self) -> str:
        return "CARTESIA"

    @property
    def is_configured(self) -> bool:
        return bool(self._api_key)

    @property
    def is_sandbox(self) -> bool:
        return False

    async def stream_synthesize(
        self,
        text: str,
        *,
        voice_id: str,
        language: str = "en",
        speaking_pace: float = 1.0,
    ) -> AsyncIterator[TTSAudioChunk]:
        if not self.is_configured:
            raise TTSError("Cartesia API key is not configured")

        try:
            import websockets
        except ImportError as exc:
            raise TTSError("websockets package is required for Cartesia streaming") from exc

        url = f"wss://api.cartesia.ai/tts/websocket?api_key={self._api_key}&cartesia_version=2024-06-10"
        t0 = time.monotonic()
        first = True

        async with websockets.connect(url) as ws:
            await ws.send(json.dumps({
                "model_id": "sonic-2",
                "transcript": text,
                "voice": {"mode": "id", "id": voice_id},
                "language": "hi" if language == "hi" else "en",
                "output_format": {
                    "container": "raw",
                    "encoding": "pcm_mulaw",
                    "sample_rate": 8000,
                },
            }))
            async for raw in ws:
                msg = json.loads(raw)
                if msg.get("type") == "chunk" and msg.get("data"):
                    ttfb = (time.monotonic() - t0) * 1000.0 if first else None
                    first = False
                    yield TTSAudioChunk(
                        audio_bytes=base64.b64decode(msg["data"]),
                        sample_rate_hz=8000,
                        encoding="mulaw",
                        is_final=False,
                        ttfb_ms=ttfb,
                    )
                elif msg.get("type") == "done":
                    yield TTSAudioChunk(audio_bytes=b"", is_final=True)
                    break

    async def health_check(self) -> dict[str, Any]:
        return {
            "provider": "CARTESIA",
            "status": "configured" if self.is_configured else "unconfigured",
            "is_sandbox": False,
        }
