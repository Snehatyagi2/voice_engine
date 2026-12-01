"""Structured post-call transcript analysis, sentiment, and outcome classification."""
from pydantic import BaseModel, Field

from voice_engine.sessions.models import CallOutcome, CallSessionState


class PostCallAnalysis(BaseModel):
    summary: str
    outcome: CallOutcome
    sentiment: str  # POSITIVE | NEUTRAL | NEGATIVE | HOSTILE
    qualified: bool = False
    objections: list[str] = Field(default_factory=list)
    action_items: list[str] = Field(default_factory=list)


def analyze_call_transcript(session: CallSessionState) -> PostCallAnalysis:
    """Derive structured outcome, sentiment, and summary from call session state."""
    if session.opted_out:
        return PostCallAnalysis(
            summary="Prospect requested opt-out during call; added to suppression list.",
            outcome=CallOutcome.OPTED_OUT,
            sentiment="NEGATIVE",
            qualified=False,
            action_items=["Verify DNC suppression synced"],
        )

    if session.escalation_triggered:
        return PostCallAnalysis(
            summary="Call escalated / transferred to a human representative.",
            outcome=CallOutcome.HUMAN_TRANSFERRED,
            sentiment="NEUTRAL",
            qualified=False,
            action_items=["Human rep follow-up"],
        )

    prospect_text = " ".join(s.text.lower() for s in session.transcript if s.speaker == "PROSPECT")
    booked = any(t.get("tool_name") == "book_meeting" and t.get("success") for t in session.tool_executions)
    if booked:
        return PostCallAnalysis(
            summary="Prospect engaged positively and booked a discovery meeting.",
            outcome=CallOutcome.MEETING_BOOKED,
            sentiment="POSITIVE",
            qualified=True,
            action_items=["Send calendar invite confirmation"],
        )

    if any(w in prospect_text for w in ("not interested", "no thanks", "busy")):
        return PostCallAnalysis(
            summary="Prospect declined interest at this time.",
            outcome=CallOutcome.NOT_QUALIFIED,
            sentiment="NEGATIVE",
            qualified=False,
            objections=["Not interested / timing"],
        )

    if any(w in prospect_text for w in ("interested", "demo", "pricing", "send details", "call back")):
        return PostCallAnalysis(
            summary="Prospect expressed interest and requested follow-up information.",
            outcome=CallOutcome.QUALIFIED,
            sentiment="POSITIVE",
            qualified=True,
            action_items=["Send approved follow-up summary"],
        )

    return PostCallAnalysis(
        summary=f"Call completed with {len(session.transcript)} transcript segments.",
        outcome=CallOutcome.OTHER,
        sentiment="NEUTRAL",
        qualified=False,
    )
