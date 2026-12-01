"""Domain models for live voice call sessions."""
from datetime import datetime, timezone
from enum import StrEnum
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class CallDirection(StrEnum):
    INBOUND = "INBOUND"
    OUTBOUND = "OUTBOUND"


class CallStatus(StrEnum):
    INITIATED = "INITIATED"
    RINGING = "RINGING"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    BUSY = "BUSY"
    NO_ANSWER = "NO_ANSWER"
    FAILED = "FAILED"
    TRANSFERRED = "TRANSFERRED"


class CallOutcome(StrEnum):
    QUALIFIED = "QUALIFIED"
    NOT_QUALIFIED = "NOT_QUALIFIED"
    MEETING_BOOKED = "MEETING_BOOKED"
    CALLBACK_REQUESTED = "CALLBACK_REQUESTED"
    NO_ANSWER = "NO_ANSWER"
    BUSY = "BUSY"
    VOICEMAIL = "VOICEMAIL"
    OPTED_OUT = "OPTED_OUT"
    HUMAN_TRANSFERRED = "HUMAN_TRANSFERRED"
    FAILED = "FAILED"
    OTHER = "OTHER"


class TranscriptSegment(BaseModel):
    speaker: str  # AGENT | PROSPECT | SYSTEM | HUMAN_REP
    text: str
    language: str = "en"
    start_ms: int | None = None
    end_ms: int | None = None
    confidence: float | None = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class CallSessionState(BaseModel):
    """Runtime call session state pinned to a specific organization and agent version."""

    call_session_id: UUID = Field(default_factory=uuid4)
    organization_id: UUID
    agent_id: UUID
    agent_version_id: UUID
    campaign_id: UUID | None = None
    prospect_id: UUID | None = None
    contact_id: UUID | None = None
    direction: CallDirection = CallDirection.OUTBOUND
    from_number: str | None = None
    to_number: str | None = None
    provider: str = "SANDBOX"
    provider_call_sid: str | None = None
    status: CallStatus = CallStatus.INITIATED
    language: str = "en"
    is_sandbox: bool = True
    correlation_id: str = Field(default_factory=lambda: f"call-{uuid4().hex[:12]}")
    transcript: list[TranscriptSegment] = Field(default_factory=list)
    tool_executions: list[dict[str, Any]] = Field(default_factory=list)
    latency_metrics: dict[str, Any] = Field(default_factory=dict)
    opted_out: bool = False
    escalation_triggered: bool = False
    started_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    answered_at: datetime | None = None
    ended_at: datetime | None = None
