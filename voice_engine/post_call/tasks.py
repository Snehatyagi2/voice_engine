"""Idempotent Celery background tasks for post-call processing and metering."""
import logging
from uuid import UUID

from app.core.celery_app import celery_app
from app.core.context import reset_execution_context, set_execution_context
from app.db.client import get_admin_client
from voice_engine.post_call.summarizer import analyze_call_transcript
from voice_engine.sessions.models import CallSessionState

logger = logging.getLogger(__name__)


@celery_app.task(name="voice_engine.post_call.process_completed_call", bind=True, max_retries=3)
def process_completed_call(self, organization_id: str, call_session_id: str) -> dict:
    """Persist transcript analysis, outcome, and voice usage metering idempotently."""
    token = set_execution_context({"organization_id": organization_id, "task_id": call_session_id})
    try:
        db = get_admin_client()
        row = (
            db.table("voice_call_sessions")
            .select("*")
            .eq("id", call_session_id)
            .eq("organization_id", organization_id)
            .single()
            .execute()
        ).data
        if not row:
            logger.warning("Post-call skipped: session %s not found for org %s", call_session_id, organization_id)
            return {"status": "not_found"}

        seg_rows = (
            db.table("voice_call_transcript_segments")
            .select("*")
            .eq("call_session_id", call_session_id)
            .eq("organization_id", organization_id)
            .order("created_at")
            .execute()
        ).data or []

        session_state = CallSessionState(
            call_session_id=UUID(call_session_id),
            organization_id=UUID(organization_id),
            agent_id=UUID(row["agent_id"]) if row.get("agent_id") else UUID(int=0),
            agent_version_id=UUID(row["agent_version_id"]) if row.get("agent_version_id") else UUID(int=0),
            opted_out=(row.get("outcome") == "OPTED_OUT"),
            escalation_triggered=bool(row.get("escalation_triggered", False)),
            transcript=[
                {"speaker": s["speaker"], "text": s["text"], "language": s.get("language", "en")}
                for s in seg_rows
            ],
        )

        analysis = analyze_call_transcript(session_state)
        db.table("voice_call_sessions").update({
            "summary": analysis.summary,
            "outcome": analysis.outcome.value,
            "sentiment": analysis.sentiment,
            "qualification_result": {"qualified": analysis.qualified},
            "objections": analysis.objections,
            "action_items": analysis.action_items,
        }).eq("id", call_session_id).eq("organization_id", organization_id).execute()

        duration = int(row.get("duration_seconds") or 0)
        if duration > 0:
            db.table("voice_usage_records").insert({
                "organization_id": organization_id,
                "call_session_id": call_session_id,
                "usage_type": "TELEPHONY_MINUTE",
                "provider": row.get("provider", "SANDBOX"),
                "quantity": round(duration / 60.0, 4),
                "unit": "minutes",
                "cost_usd": float(row.get("cost_usd") or 0.0),
            }).execute()

        return {"status": "processed", "outcome": analysis.outcome.value}
    finally:
        reset_execution_context(token)
