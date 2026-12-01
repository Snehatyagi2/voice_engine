"""Server-side ethical calling & compliance policy enforcement."""
from datetime import datetime
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field

from voice_engine.compliance.kill_switch import EmergencyKillSwitch
from voice_engine.config import get_voice_settings


class ComplianceCheckResult(BaseModel):
    allowed: bool
    reasons: list[str] = Field(default_factory=list)
    is_sandbox_only: bool = False


class CompliancePolicyEngine:
    """Enforces consent, DNC, calling windows, frequency limits, and kill switch before dialing."""

    def __init__(self, kill_switch: EmergencyKillSwitch | None = None) -> None:
        self._kill_switch = kill_switch or EmergencyKillSwitch()

    def evaluate_outbound_call(
        self,
        *,
        organization_id: UUID,
        phone_number: str,
        recipient_timezone: str = "UTC",
        is_suppressed: bool = False,
        has_valid_consent: bool = False,
        tenant_outbound_enabled: bool = False,
        require_consent: bool = True,
        calling_window_start_hour: int = 9,
        calling_window_end_hour: int = 20,
        attempts_so_far: int = 0,
        max_attempts_per_lead: int = 3,
        calls_today: int = 0,
        max_daily_calls_per_lead: int = 1,
        now_utc: datetime | None = None,
        sandbox_mode: bool = False,
    ) -> ComplianceCheckResult:
        reasons: list[str] = []

        engaged, ks_reason = self._kill_switch.is_engaged()
        if engaged:
            reasons.append(f"GLOBAL_KILL_SWITCH_ACTIVE: {ks_reason}")

        if is_suppressed:
            reasons.append("RECIPIENT_ON_DNC_SUPPRESSION_LIST")

        if require_consent and not has_valid_consent:
            reasons.append("MISSING_LAWFUL_CONSENT")

        if attempts_so_far >= max_attempts_per_lead:
            reasons.append("MAX_ATTEMPTS_EXCEEDED")

        if calls_today >= max_daily_calls_per_lead:
            reasons.append("DAILY_CALL_LIMIT_EXCEEDED")

        # Calling window check in recipient's local timezone
        try:
            tz = ZoneInfo(recipient_timezone)
        except Exception:
            tz = ZoneInfo("UTC")
        ref_now = now_utc or datetime.now(tz)
        local_hour = ref_now.astimezone(tz).hour
        if not (calling_window_start_hour <= local_hour < calling_window_end_hour):
            reasons.append(
                f"OUTSIDE_CALLING_WINDOW (local_hour={local_hour}, "
                f"allowed={calling_window_start_hour}-{calling_window_end_hour})"
            )

        settings = get_voice_settings()
        if not sandbox_mode:
            if not settings.voice_outbound_enabled:
                reasons.append("PLATFORM_OUTBOUND_DISABLED_UNTIL_VERIFIED")
            if not tenant_outbound_enabled:
                reasons.append("TENANT_OUTBOUND_NOT_ENABLED")

        return ComplianceCheckResult(
            allowed=len(reasons) == 0,
            reasons=reasons,
            is_sandbox_only=sandbox_mode,
        )
