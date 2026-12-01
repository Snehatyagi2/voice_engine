"""ElevenLabs WebSocket streaming TTS adapter."""
import base64
import json
import time
from collections.abc import AsyncIterator
from typing import Any

from voice_engine.config import get_voice_settings
from voice_engine.exceptions import TTSError
from voice_engine.providers.tts.base import TTSAudioChunk


class ElevenLabsTTSProvider:
    def __init__(self, api_key: str | None = None) -> None:
        settings = get_voice_settings()
        self._api_key = (api_key or settings.elevenlabs_api_key or "").strip()

    @property
    def name(self) -> str:
        return "ELEVENLABS"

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
            raise TTSError("ElevenLabs API key is not configured")

        try:
            import websockets
        except ImportError as exc:
            raise TTSError("websockets package is required for ElevenLabs streaming") from exc

        model_id = "eleven_multilingual_v2" if language in ("hi", "hinglish") else "eleven_flash_v2_5"
        url = (
            f"wss://api.elevenlabs.io/v1/text-to-speech/{voice_id}/stream-input"
            f"?model_id={model_id}&output_format=ulaw_8000&optimize_streaming_latency=3"
        )
        t0 = time.monotonic()
        first = True

        async with websockets.connect(url) as ws:
            await ws.send(json.dumps({
                "text": " ",
                "voice_settings": {"stability": 0.5, "similarity_boost": 0.75, "speed": speaking_pace},
                "xi_api_key": self._api_key,
            }))
            await ws.send(json.dumps({"text": text, "try_trigger_generation": True}))
            await ws.send(json.dumps({"text": ""}))

            async for raw in ws:
                msg = json.loads(raw)
                audio_b64 = msg.get("audio")
                is_final = bool(msg.get("isFinal", False))
                if audio_b64:
                    ttfb = (time.monotonic() - t0) * 1000.0 if first else None
                    first = False
                    yield TTSAudioChunk(
                        audio_bytes=base64.b64decode(audio_b64),
                        sample_rate_hz=8000,
                        encoding="mulaw",
                        is_final=is_final,
                        ttfb_ms=ttfb,
                    )
                if is_final:
                    break

    async def health_check(self) -> dict[str, Any]:
        return {
            "provider": "ELEVENLABS",
            "status": "configured" if self.is_configured else "unconfigured",
            "is_sandbox": False,
        }
