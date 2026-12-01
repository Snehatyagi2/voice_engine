"""Twilio Telephony Provider adapter with HMAC-SHA1 signature verification."""
import base64
import hashlib
import hmac
import logging
from typing import Any

import httpx

from voice_engine.config import get_voice_settings
from voice_engine.exceptions import TelephonyError
from voice_engine.providers.telephony.base import TelephonyCallResult

logger = logging.getLogger(__name__)


class TwilioTelephonyProvider:
    def __init__(self, account_sid: str | None = None, auth_token: str | None = None) -> None:
        settings = get_voice_settings()
        self._account_sid = (account_sid or settings.twilio_account_sid or "").strip()
        self._auth_token = (auth_token or settings.twilio_auth_token or "").strip()

    @property
    def name(self) -> str:
        return "TWILIO"

    @property
    def is_configured(self) -> bool:
        return bool(self._account_sid and self._auth_token)

    @property
    def is_sandbox(self) -> bool:
        return False

    async def initiate_outbound_call(
        self,
        *,
        from_number: str,
        to_number: str,
        webhook_url: str,
        status_callback_url: str | None = None,
    ) -> TelephonyCallResult:
        if not self.is_configured:
            raise TelephonyError("Twilio credentials are not configured")

        endpoint = f"https://api.twilio.com/2010-04-01/Accounts/{self._account_sid}/Calls.json"
        data: dict[str, Any] = {
            "From": from_number,
            "To": to_number,
            "Url": webhook_url,
        }
        if status_callback_url:
            data["StatusCallback"] = status_callback_url

        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(endpoint, data=data, auth=(self._account_sid, self._auth_token))
            if resp.status_code >= 400:
                raise TelephonyError(f"Twilio outbound call failed with status {resp.status_code}")
            payload = resp.json()
            return TelephonyCallResult(
                provider="TWILIO",
                provider_call_sid=payload["sid"],
                status=payload.get("status", "queued").upper(),
                is_sandbox=False,
            )

    async def hangup_call(self, provider_call_sid: str) -> bool:
        if not self.is_configured:
            raise TelephonyError("Twilio credentials are not configured")
        endpoint = f"https://api.twilio.com/2010-04-01/Accounts/{self._account_sid}/Calls/{provider_call_sid}.json"
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(endpoint, data={"Status": "completed"}, auth=(self._account_sid, self._auth_token))
            return resp.status_code < 400

    async def transfer_call(self, provider_call_sid: str, target_number: str) -> bool:
        if not self.is_configured:
            raise TelephonyError("Twilio credentials are not configured")
        twiml = f"<Response><Dial>{target_number}</Dial></Response>"
        endpoint = f"https://api.twilio.com/2010-04-01/Accounts/{self._account_sid}/Calls/{provider_call_sid}.json"
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(endpoint, data={"Twiml": twiml}, auth=(self._account_sid, self._auth_token))
            return resp.status_code < 400

    def verify_webhook_signature(
        self,
        *,
        url: str,
        params: dict[str, str],
        signature: str,
    ) -> bool:
        if not self._auth_token or not signature:
            return False
        s = url + "".join(f"{k}{params[k]}" for k in sorted(params.keys()))
        mac = hmac.new(self._auth_token.encode("utf-8"), s.encode("utf-8"), hashlib.sha1)
        expected = base64.b64encode(mac.digest()).decode("utf-8")
        return hmac.compare_digest(expected, signature)

    async def health_check(self) -> dict[str, Any]:
        return {
            "provider": "TWILIO",
            "status": "configured" if self.is_configured else "unconfigured",
            "is_sandbox": False,
        }
