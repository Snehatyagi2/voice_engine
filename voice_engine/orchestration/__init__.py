"""Real-time audio streaming, VAD, barge-in, and pipeline orchestration."""
from voice_engine.orchestration.pipeline import VoiceCallPipeline
from voice_engine.orchestration.vad import EnergyVAD

__all__ = ["EnergyVAD", "VoiceCallPipeline"]
