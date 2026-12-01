"""Global and tenant-level emergency outbound call kill switch."""
import logging
from typing import Any

logger = logging.getLogger(__name__)

_GLOBAL_KILL_SWITCH_REDIS_KEY = "voice:global:outbound_kill_switch"


class EmergencyKillSwitch:
    """Checks and controls the global outbound calling kill switch."""

    def __init__(self, redis_client: Any | None = None, db_client: Any | None = None) -> None:
        self._redis = redis_client
        self._db = db_client
        self._local_flag = False
        self._local_reason: str | None = None

    def is_engaged(self) -> tuple[bool, str | None]:
        if self._redis is not None:
            try:
                val = self._redis.get(_GLOBAL_KILL_SWITCH_REDIS_KEY)
                if val is not None:
                    text = val.decode("utf-8") if isinstance(val, bytes) else str(val)
                    if text.startswith("1:"):
                        return True, text[2:] or "Global emergency kill switch engaged"
                    if text == "1":
                        return True, "Global emergency kill switch engaged"
            except Exception as exc:
                logger.warning("Redis kill-switch read failed: %s", exc)

        if self._db is not None:
            try:
                res = (
                    self._db.table("voice_platform_controls")
                    .select("global_outbound_kill_switch, kill_switch_reason")
                    .eq("id", 1)
                    .single()
                    .execute()
                )
                row = res.data or {}
                if row.get("global_outbound_kill_switch"):
                    return True, row.get("kill_switch_reason") or "Global emergency kill switch engaged"
            except Exception as exc:
                logger.warning("DB kill-switch read failed: %s", exc)

        return self._local_flag, self._local_reason

    def engage(self, reason: str = "Emergency stop by platform operator") -> None:
        self._local_flag = True
        self._local_reason = reason
        if self._redis is not None:
            try:
                self._redis.set(_GLOBAL_KILL_SWITCH_REDIS_KEY, f"1:{reason}")
            except Exception as exc:
                logger.warning("Redis kill-switch engage failed: %s", exc)
        if self._db is not None:
            try:
                self._db.table("voice_platform_controls").update({
                    "global_outbound_kill_switch": True,
                    "kill_switch_reason": reason,
                }).eq("id", 1).execute()
            except Exception as exc:
                logger.warning("DB kill-switch engage failed: %s", exc)

    def release(self) -> None:
        self._local_flag = False
        self._local_reason = None
        if self._redis is not None:
            try:
                self._redis.delete(_GLOBAL_KILL_SWITCH_REDIS_KEY)
            except Exception as exc:
                logger.warning("Redis kill-switch release failed: %s", exc)
        if self._db is not None:
            try:
                self._db.table("voice_platform_controls").update({
                    "global_outbound_kill_switch": False,
                    "kill_switch_reason": None,
                }).eq("id", 1).execute()
            except Exception as exc:
                logger.warning("DB kill-switch release failed: %s", exc)
