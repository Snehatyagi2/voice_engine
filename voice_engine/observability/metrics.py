"""Call latency measurements and PII-safe structured logging."""
import logging
import time
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

logger = logging.getLogger("voice_engine.observability")


class CallLatencyMetrics(BaseModel):
    """Latency metrics captured per conversational turn and averaged per call."""

    stt_latencies_ms: list[float] = Field(default_factory=list)
    llm_ttft_ms: list[float] = Field(default_factory=list)
    tts_ttfb_ms: list[float] = Field(default_factory=list)
    ttfa_ms: list[float] = Field(default_factory=list)
    barge_in_count: int = 0

    def record_turn(
        self,
        *,
        stt_ms: float | None = None,
        llm_ttft: float | None = None,
        tts_ttfb: float | None = None,
        total_ttfa: float | None = None,
    ) -> None:
        if stt_ms is not None:
            self.stt_latencies_ms.append(round(stt_ms, 2))
        if llm_ttft is not None:
            self.llm_ttft_ms.append(round(llm_ttft, 2))
        if tts_ttfb is not None:
            self.tts_ttfb_ms.append(round(tts_ttfb, 2))
        if total_ttfa is not None:
            self.ttfa_ms.append(round(total_ttfa, 2))

    def summary(self) -> dict[str, Any]:
        def _avg(vals: list[float]) -> float | None:
            return round(sum(vals) / len(vals), 2) if vals else None

        return {
            "avg_stt_ms": _avg(self.stt_latencies_ms),
            "avg_llm_ttft_ms": _avg(self.llm_ttft_ms),
            "avg_tts_ttfb_ms": _avg(self.tts_ttfb_ms),
            "avg_ttfa_ms": _avg(self.ttfa_ms),
            "turn_count": len(self.ttfa_ms),
            "barge_in_count": self.barge_in_count,
        }


def log_voice_event(
    event: str,
    *,
    organization_id: UUID | str,
    call_session_id: UUID | str,
    correlation_id: str | None = None,
    extra: dict[str, Any] | None = None,
) -> None:
    """Emit structured operational log without PII, secrets, or tokens."""
    payload = {
        "event": event,
        "organization_id": str(organization_id),
        "call_session_id": str(call_session_id),
        "correlation_id": correlation_id,
        "ts": time.time(),
    }
    if extra:
        payload.update(extra)
    logger.info("voice_event %s", payload)
