"""Sandbox telephony adapter for local testing and simulation (never places real PSTN calls)."""
from typing import Any
from uuid import uuid4

from voice_engine.providers.telephony.base import TelephonyCallResult


class SandboxTelephonyProvider:
    """Explicitly labeled sandbox telephony provider for deterministic local & CI testing."""

    @property
    def name(self) -> str:
        return "SANDBOX"

    @property
    def is_configured(self) -> bool:
        return True

    @property
    def is_sandbox(self) -> bool:
        return True

    async def initiate_outbound_call(
        self,
        *,
        from_number: str,
        to_number: str,
        webhook_url: str,
        status_callback_url: str | None = None,
    ) -> TelephonyCallResult:
        return TelephonyCallResult(
            provider="SANDBOX",
            provider_call_sid=f"sandbox-call-{uuid4().hex[:16]}",
            status="INITIATED",
            is_sandbox=True,
            metadata={
                "note": "Sandbox simulated call — no real PSTN call placed",
                "from_number": from_number,
                "to_number": to_number,
            },
        )

    async def hangup_call(self, provider_call_sid: str) -> bool:
        return True

    async def transfer_call(self, provider_call_sid: str, target_number: str) -> bool:
        return True

    def verify_webhook_signature(
        self,
        *,
        url: str,
        params: dict[str, str],
        signature: str,
    ) -> bool:
        return signature == "sandbox-valid-signature"

    async def health_check(self) -> dict[str, Any]:
        return {"provider": "SANDBOX", "status": "healthy", "is_sandbox": True}
