"""Typed exception hierarchy for the Voice Engine."""


class VoiceEngineError(Exception):
    """Base exception for all voice engine failures."""


class TenantIsolationError(VoiceEngineError):
    """Raised when a cross-tenant access or missing tenant context is detected."""


class ComplianceViolationError(VoiceEngineError):
    """Raised when a call violates DNC, consent, calling window, or kill switch rules."""


class OutboundDisabledError(ComplianceViolationError):
    """Raised when outbound calling is disabled globally or for the tenant."""


class CallSessionError(VoiceEngineError):
    """Raised for invalid call session state transitions or missing sessions."""


class ProviderError(VoiceEngineError):
    """Base exception for Telephony, STT, LLM, and TTS provider errors."""


class TelephonyError(ProviderError):
    """Telephony adapter error."""


class STTError(ProviderError):
    """Speech-to-text streaming error."""


class TTSError(ProviderError):
    """Text-to-speech streaming error."""


class ToolExecutionError(VoiceEngineError):
    """Raised when a live in-call tool fails validation or permission checks."""


class BargeInInterrupt(Exception):
    """Control-flow signal raised when user speech interrupts active TTS playback."""
