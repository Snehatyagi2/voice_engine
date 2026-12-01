"""Telephony provider interfaces and adapters."""
from voice_engine.providers.telephony.base import TelephonyCallResult, TelephonyProvider
from voice_engine.providers.telephony.sandbox import SandboxTelephonyProvider
from voice_engine.providers.telephony.twilio_adapter import TwilioTelephonyProvider

__all__ = [
    "SandboxTelephonyProvider",
    "TelephonyCallResult",
    "TelephonyProvider",
    "TwilioTelephonyProvider",
]
