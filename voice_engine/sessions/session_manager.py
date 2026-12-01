"""Call session lifecycle manager and signed media stream tokens."""
import hashlib
import hmac
import logging
import time
from datetime import datetime, timezone
from uuid import UUID

from voice_engine.config import get_voice_settings
from voice_engine.exceptions import CallSessionError, TenantIsolationError
from voice_engine.sessions.models import (
    CallDirection,
    CallSessionState,
    CallStatus,
    TranscriptSegment,
)
from voice_engine.sessions.redis_state import RedisSessionStore

logger = logging.getLogger(__name__)

_ALLOWED_TRANSITIONS: dict[CallStatus, set[CallStatus]] = {
    CallStatus.INITIATED: {CallStatus.RINGING, CallStatus.IN_PROGRESS, CallStatus.FAILED, CallStatus.COMPLETED},
    CallStatus.RINGING: {CallStatus.IN_PROGRESS, CallStatus.BUSY, CallStatus.NO_ANSWER, CallStatus.FAILED, CallStatus.COMPLETED},
    CallStatus.IN_PROGRESS: {CallStatus.COMPLETED, CallStatus.FAILED, CallStatus.TRANSFERRED},
    CallStatus.COMPLETED: set(),
    CallStatus.BUSY: set(),
    CallStatus.NO_ANSWER: set(),
    CallStatus.FAILED: set(),
    CallStatus.TRANSFERRED: {CallStatus.COMPLETED},
}


def mint_stream_token(
    organization_id: UUID | str,
    call_session_id: UUID | str,
    ttl_seconds: int = 900,
) -> str:
    """Create an HMAC-SHA256 signed token authorizing a media WebSocket stream."""
    secret = get_voice_settings().voice_stream_signing_secret.encode("utf-8")
    expires_at = int(time.time()) + ttl_seconds
    payload = f"{organization_id}:{call_session_id}:{expires_at}"
    sig = hmac.new(secret, payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{expires_at}.{sig}"


def verify_stream_token(
    token: str,
    organization_id: UUID | str,
    call_session_id: UUID | str,
) -> bool:
    """Verify a signed media WebSocket token against tenant and call IDs."""
    try:
        exp_str, provided_sig = token.split(".", 1)
        expires_at = int(exp_str)
    except ValueError:
        return False
    if expires_at < int(time.time()):
        return False
    secret = get_voice_settings().voice_stream_signing_secret.encode("utf-8")
    payload = f"{organization_id}:{call_session_id}:{expires_at}"
    expected_sig = hmac.new(secret, payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return hmac.compare_digest(provided_sig, expected_sig)


class CallSessionManager:
    """Coordinates call lifecycle state transitions with tenant isolation."""

    def __init__(self, store: RedisSessionStore | None = None) -> None:
        self._store = store or RedisSessionStore()

    def create_session(
        self,
        *,
        organization_id: UUID,
        agent_id: UUID,
        agent_version_id: UUID,
        direction: CallDirection = CallDirection.OUTBOUND,
        campaign_id: UUID | None = None,
        prospect_id: UUID | None = None,
        contact_id: UUID | None = None,
        from_number: str | None = None,
        to_number: str | None = None,
        provider: str = "SANDBOX",
        is_sandbox: bool = True,
        language: str = "en",
    ) -> CallSessionState:
        state = CallSessionState(
            organization_id=organization_id,
            agent_id=agent_id,
            agent_version_id=agent_version_id,
            campaign_id=campaign_id,
            prospect_id=prospect_id,
            contact_id=contact_id,
            direction=direction,
            from_number=from_number,
            to_number=to_number,
            provider=provider,
            is_sandbox=is_sandbox,
            language=language,
        )
        self._store.save(state)
        return state

    def get_session(self, organization_id: UUID, call_session_id: UUID) -> CallSessionState:
        state = self._store.get(organization_id, call_session_id)
        if state is None:
            raise CallSessionError(f"Call session not found: {call_session_id}")
        if state.organization_id != organization_id:
            raise TenantIsolationError("Cross-tenant call session access denied")
        return state

    def transition(
        self,
        organization_id: UUID,
        call_session_id: UUID,
        new_status: CallStatus,
    ) -> CallSessionState:
        state = self.get_session(organization_id, call_session_id)
        if state.status == new_status:
            return state
        allowed = _ALLOWED_TRANSITIONS.get(state.status, set())
        if new_status not in allowed:
            raise CallSessionError(f"Invalid transition {state.status} -> {new_status}")
        state.status = new_status
        now = datetime.now(timezone.utc)
        if new_status == CallStatus.IN_PROGRESS and state.answered_at is None:
            state.answered_at = now
        if new_status in {CallStatus.COMPLETED, CallStatus.BUSY, CallStatus.NO_ANSWER, CallStatus.FAILED}:
            state.ended_at = now
        self._store.save(state)
        return state

    def append_transcript(
        self,
        organization_id: UUID,
        call_session_id: UUID,
        segment: TranscriptSegment,
    ) -> CallSessionState:
        state = self.get_session(organization_id, call_session_id)
        state.transcript.append(segment)
        self._store.save(state)
        return state

    def mark_opted_out(self, organization_id: UUID, call_session_id: UUID) -> CallSessionState:
        state = self.get_session(organization_id, call_session_id)
        state.opted_out = True
        self._store.save(state)
        return state
