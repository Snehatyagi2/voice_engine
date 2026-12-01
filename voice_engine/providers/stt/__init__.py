"""Speech-to-Text streaming provider interfaces and adapters."""
from voice_engine.providers.stt.base import STTTranscriptEvent, StreamingSTTProvider
from voice_engine.providers.stt.sandbox import SandboxSTTProvider

__all__ = ["STTTranscriptEvent", "SandboxSTTProvider", "StreamingSTTProvider"]
