"""Voice engine configuration and safe defaults."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class VoiceEngineSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    voice_engine_enabled: bool = True
    # Safety default: outbound PSTN calling is disabled until verified provider,
    # credentials, consent, and compliance configuration are confirmed.
    voice_outbound_enabled: bool = False

    voice_stream_signing_secret: str = "dev-voice-stream-secret-change-in-production"
    voice_default_telephony_provider: str = "SANDBOX"
    voice_default_stt_provider: str = "SANDBOX"
    voice_default_llm_provider: str = "GEMINI"
    voice_default_tts_provider: str = "SANDBOX"

    # Provider credentials (empty by default; triggers Sandbox fallback when absent)
    twilio_account_sid: str | None = None
    twilio_auth_token: str | None = None
    exotel_api_key: str | None = None
    exotel_api_token: str | None = None
    exotel_account_sid: str | None = None
    telnyx_api_key: str | None = None
    deepgram_api_key: str | None = None
    elevenlabs_api_key: str | None = None
    cartesia_api_key: str | None = None

    # Audio & latency budgets
    voice_sample_rate_hz: int = 8000
    voice_max_call_duration_seconds: int = 600
    voice_silence_timeout_seconds: float = 8.0
    voice_session_ttl_seconds: int = 3600
    voice_barge_in_enabled: bool = True


@lru_cache(maxsize=1)
def get_voice_settings() -> VoiceEngineSettings:
    return VoiceEngineSettings()
