"""Voice Activity Detection (VAD) and barge-in detector."""
import audioop
import struct


class EnergyVAD:
    """Lightweight PCM/mu-law energy VAD for barge-in detection and silence tracking."""

    def __init__(self, energy_threshold: int = 350, min_speech_frames: int = 2) -> None:
        self._threshold = energy_threshold
        self._min_frames = min_speech_frames
        self._consecutive_speech = 0

    def is_speech(self, audio_frame: bytes, encoding: str = "mulaw") -> bool:
        if not audio_frame:
            return False
        if audio_frame.startswith(b"TEXT:"):
            return True
        try:
            pcm = audioop.ulaw2lin(audio_frame, 2) if encoding == "mulaw" else audio_frame
            rms = audioop.rms(pcm, 2)
        except Exception:
            # Fallback byte energy if frame length is odd
            samples = struct.unpack(f"<{len(audio_frame)}B", audio_frame)
            rms = sum(abs(s - 128) for s in samples) // max(1, len(samples)) * 10
        if rms >= self._threshold:
            self._consecutive_speech += 1
        else:
            self._consecutive_speech = 0
        return self._consecutive_speech >= self._min_frames

    def reset(self) -> None:
        self._consecutive_speech = 0
