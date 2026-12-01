"""Text-to-Speech streaming provider interfaces and adapters."""
from voice_engine.providers.tts.base import StreamingTTSProvider, TTSAudioChunk
from voice_engine.providers.tts.sandbox import SandboxTTSProvider

__all__ = ["SandboxTTSProvider", "StreamingTTSProvider", "TTSAudioChunk"]
