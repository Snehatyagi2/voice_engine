"""Telephony provider protocol."""
from typing import Any, Protocol
from pydantic import BaseModel


class TelephonyCallResult(BaseModel):
    provider: str
    provider_call_sid: str
    status: str
    is_sandbox: bool = False
    metadata: dict[str, Any] = {}


class TelephonyProvider(Protocol):
    @property
    def name(self) -> str: ...

    @property
    def is_configured(self) -> bool: ...

    @property
    def is_sandbox(self) -> bool: ...

    async def initiate_outbound_call(
        self,
        *,
        from_number: str,
        to_number: str,
        webhook_url: str,
        status_callback_url: str | None = None,
    ) -> TelephonyCallResult: ...

    async def hangup_call(self, provider_call_sid: str) -> bool: ...

    async def transfer_call(self, provider_call_sid: str, target_number: str) -> bool: ...

    def verify_webhook_signature(
        self,
        *,
        url: str,
        params: dict[str, str],
        signature: str,
    ) -> bool: ...

    async def health_check(self) -> dict[str, Any]: ...
