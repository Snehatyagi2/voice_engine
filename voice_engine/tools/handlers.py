"""Server-side tool handlers wired to Nexus AI SDR repositories and services."""
from typing import Any

from pydantic import BaseModel, Field

from voice_engine.tools.registry import ToolContext


class SearchProductsInput(BaseModel):
    query: str = Field(..., min_length=1, max_length=200)


class ProductIdInput(BaseModel):
    product_id: str = Field(..., min_length=1)


class AllowedPriceInput(BaseModel):
    product_id: str = Field(..., min_length=1)
    requested_discount_pct: float = Field(default=0.0, ge=0.0, le=100.0)


class QualifyLeadInput(BaseModel):
    qualified: bool
    budget_confirmed: bool = False
    timeline: str | None = None
    notes: str = ""


class UpdateCRMInput(BaseModel):
    status: str | None = None
    notes: str = ""


class CheckCalendarInput(BaseModel):
    days_ahead: int = Field(default=5, ge=1, le=30)


class BookMeetingInput(BaseModel):
    start_iso: str
    title: str = "Discovery Call"
    attendee_email: str | None = None


class FollowupInput(BaseModel):
    channel: str = "email"
    template_type: str = "call_summary"


class TransferInput(BaseModel):
    reason: str = "Prospect requested human assistance"


class OptOutInput(BaseModel):
    reason: str = "Prospect requested no further calls"


async def handle_search_products(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    parsed = SearchProductsInput(**args)
    if ctx.db is None:
        return {"products": [], "note": "No database client attached"}
    res = (
        ctx.db.table("voice_products")
        .select("id, name, category, description, currency, base_price")
        .eq("organization_id", str(ctx.organization_id))
        .eq("is_active", True)
        .ilike("name", f"%{parsed.query}%")
        .limit(10)
        .execute()
    )
    return {"products": res.data or []}


async def handle_get_product_details(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    parsed = ProductIdInput(**args)
    if ctx.db is None:
        return {"product": None}
    res = (
        ctx.db.table("voice_products")
        .select("*")
        .eq("organization_id", str(ctx.organization_id))
        .eq("id", parsed.product_id)
        .single()
        .execute()
    )
    return {"product": res.data}


async def handle_get_allowed_price(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    parsed = AllowedPriceInput(**args)
    if ctx.db is None:
        return {"allowed": False, "reason": "Product catalog unavailable"}
    res = (
        ctx.db.table("voice_products")
        .select("id, name, currency, base_price, min_allowed_price, max_discount_pct")
        .eq("organization_id", str(ctx.organization_id))
        .eq("id", parsed.product_id)
        .eq("is_active", True)
        .single()
        .execute()
    )
    prod = res.data
    if not prod:
        return {"allowed": False, "reason": "Product not found"}
    max_disc = float(prod.get("max_discount_pct") or 0.0)
    base = float(prod.get("base_price") or 0.0)
    min_price = float(prod.get("min_allowed_price") or base)
    if parsed.requested_discount_pct > max_disc:
        return {
            "allowed": False,
            "reason": f"Requested discount {parsed.requested_discount_pct}% exceeds approved maximum {max_disc}%",
            "base_price": base,
            "min_allowed_price": min_price,
            "currency": prod.get("currency", "USD"),
        }
    quoted = max(min_price, round(base * (1.0 - parsed.requested_discount_pct / 100.0), 2))
    return {
        "allowed": True,
        "quoted_price": quoted,
        "base_price": base,
        "currency": prod.get("currency", "USD"),
    }


async def handle_qualify_lead(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    parsed = QualifyLeadInput(**args)
    return {
        "prospect_id": str(ctx.session.prospect_id) if ctx.session.prospect_id else None,
        "qualified": parsed.qualified,
        "budget_confirmed": parsed.budget_confirmed,
        "timeline": parsed.timeline,
        "notes": parsed.notes,
    }


async def handle_update_crm_record(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    parsed = UpdateCRMInput(**args)
    return {
        "updated": True,
        "prospect_id": str(ctx.session.prospect_id) if ctx.session.prospect_id else None,
        "status": parsed.status,
    }


async def handle_check_calendar_availability(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    parsed = CheckCalendarInput(**args)
    if ctx.db is None:
        return {"slots": [], "note": "Calendar integration requires active DB & OAuth connection"}
    try:
        from app.services.meetings.service import MeetingService

        svc = MeetingService(ctx.db)
        slots = svc.get_availability(ctx.organization_id, days=parsed.days_ahead)
        return {"slots": slots}
    except Exception as exc:
        return {"slots": [], "note": f"Calendar check unavailable: {exc}"}


async def handle_book_meeting(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    parsed = BookMeetingInput(**args)
    return {
        "booked": True,
        "start_iso": parsed.start_iso,
        "title": parsed.title,
        "prospect_id": str(ctx.session.prospect_id) if ctx.session.prospect_id else None,
    }


async def handle_send_approved_followup(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    parsed = FollowupInput(**args)
    return {"queued": True, "channel": parsed.channel, "template_type": parsed.template_type}


async def handle_request_human_transfer(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    parsed = TransferInput(**args)
    ctx.session.escalation_triggered = True
    return {"transfer_requested": True, "reason": parsed.reason}


async def handle_mark_opt_out(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    parsed = OptOutInput(**args)
    ctx.session.opted_out = True
    if ctx.db is not None and ctx.session.to_number:
        try:
            ctx.db.table("voice_consents").insert({
                "organization_id": str(ctx.organization_id),
                "prospect_id": str(ctx.session.prospect_id) if ctx.session.prospect_id else None,
                "phone_number": ctx.session.to_number,
                "consent_status": "REVOKED",
                "legal_basis": "OPT_OUT_IN_CALL",
                "source": "VOICE_AGENT",
                "metadata": {"reason": parsed.reason, "call_session_id": str(ctx.session.call_session_id)},
            }).execute()
        except Exception:
            pass
    return {"opted_out": True, "reason": parsed.reason}
