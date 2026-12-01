"""Redis-backed distributed session state with strict tenant key namespacing."""
import logging
from typing import Any
from uuid import UUID

from voice_engine.config import get_voice_settings
from voice_engine.exceptions import TenantIsolationError
from voice_engine.sessions.models import CallSessionState

logger = logging.getLogger(__name__)


def session_redis_key(organization_id: UUID | str, call_session_id: UUID | str) -> str:
    """Tenant-namespaced Redis key for call session state."""
    return f"voice:{organization_id}:session:{call_session_id}"


def session_lock_key(organization_id: UUID | str, call_session_id: UUID | str) -> str:
    """Tenant-namespaced Redis key for distributed session locking."""
    return f"voice:{organization_id}:lock:{call_session_id}"


class RedisSessionStore:
    """Stores and retrieves active call sessions in Redis with in-memory fallback."""

    def __init__(self, redis_client: Any | None = None, ttl_seconds: int | None = None) -> None:
        self._redis = redis_client
        self._ttl = ttl_seconds or get_voice_settings().voice_session_ttl_seconds
        self._memory_fallback: dict[str, str] = {}

    def save(self, state: CallSessionState) -> None:
        key = session_redis_key(state.organization_id, state.call_session_id)
        payload = state.model_dump_json()
        if self._redis is not None:
            try:
                self._redis.setex(key, self._ttl, payload)
                return
            except Exception as exc:
                logger.warning("Redis save failed, using process fallback: call=%s err=%s", state.call_session_id, exc)
        self._memory_fallback[key] = payload

    def get(self, organization_id: UUID | str, call_session_id: UUID | str) -> CallSessionState | None:
        key = session_redis_key(organization_id, call_session_id)
        raw: str | bytes | None = None
        if self._redis is not None:
            try:
                raw = self._redis.get(key)
            except Exception as exc:
                logger.warning("Redis get failed, checking fallback: call=%s err=%s", call_session_id, exc)
        if raw is None:
            raw = self._memory_fallback.get(key)
        if raw is None:
            return None
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8")
        state = CallSessionState.model_validate_json(raw)
        if str(state.organization_id) != str(organization_id):
            raise TenantIsolationError("Session organization_id mismatch")
        return state

    def delete(self, organization_id: UUID | str, call_session_id: UUID | str) -> None:
        key = session_redis_key(organization_id, call_session_id)
        self._memory_fallback.pop(key, None)
        if self._redis is not None:
            try:
                self._redis.delete(key)
            except Exception as exc:
                logger.warning("Redis delete failed: call=%s err=%s", call_session_id, exc)
