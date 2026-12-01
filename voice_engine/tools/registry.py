"""Tool registry, permission enforcement, idempotency, and execution logging."""
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from voice_engine.conversation.agent_config import AgentToolsConfig
from voice_engine.exceptions import ToolExecutionError
from voice_engine.sessions.models import CallSessionState


class ToolResult(BaseModel):
    tool_name: str
    success: bool
    data: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None
    idempotency_key: str | None = None


class ToolContext:
    """Server-derived context; tenant IDs are NEVER accepted from LLM arguments."""

    def __init__(
        self,
        *,
        session: CallSessionState,
        permissions: AgentToolsConfig,
        db_client: Any | None = None,
    ) -> None:
        self.session = session
        self.organization_id: UUID = session.organization_id
        self.permissions = permissions
        self.db = db_client


_PERMISSION_MAP: dict[str, str] = {
    "search_products": "allow_product_search",
    "get_product_details": "allow_product_search",
    "get_allowed_price": "allow_price_lookup",
    "qualify_lead": "allow_lead_qualification",
    "update_crm_record": "allow_crm_update",
    "check_calendar_availability": "allow_calendar_booking",
    "book_meeting": "allow_calendar_booking",
    "send_approved_followup": "allow_followup",
    "request_human_transfer": "allow_human_transfer",
    "mark_opt_out": "allow_opt_out",
}


class VoiceToolRegistry:
    """Executes validated, permission-checked, idempotent server-side voice tools."""

    def __init__(self) -> None:
        self._idempotency_cache: dict[str, ToolResult] = {}

    def is_permitted(self, tool_name: str, permissions: AgentToolsConfig) -> bool:
        attr = _PERMISSION_MAP.get(tool_name)
        if attr is None:
            return False
        return bool(getattr(permissions, attr, False))

    async def execute(
        self,
        tool_name: str,
        args: dict[str, Any],
        ctx: ToolContext,
        *,
        idempotency_key: str | None = None,
    ) -> ToolResult:
        if not self.is_permitted(tool_name, ctx.permissions):
            raise ToolExecutionError(f"Tool '{tool_name}' is not permitted for this agent version")

        if idempotency_key:
            cache_key = f"{ctx.organization_id}:{ctx.session.call_session_id}:{tool_name}:{idempotency_key}"
            if cache_key in self._idempotency_cache:
                return self._idempotency_cache[cache_key]

        from voice_engine.tools import handlers

        handler = getattr(handlers, f"handle_{tool_name}", None)
        if handler is None:
            raise ToolExecutionError(f"Unknown voice tool: {tool_name}")

        try:
            data = await handler(args, ctx)
            result = ToolResult(
                tool_name=tool_name,
                success=True,
                data=data,
                idempotency_key=idempotency_key,
            )
        except Exception as exc:
            result = ToolResult(
                tool_name=tool_name,
                success=False,
                error=str(exc),
                idempotency_key=idempotency_key,
            )

        ctx.session.tool_executions.append({
            "tool_name": tool_name,
            "success": result.success,
            "idempotency_key": idempotency_key,
        })
        if idempotency_key:
            cache_key = f"{ctx.organization_id}:{ctx.session.call_session_id}:{tool_name}:{idempotency_key}"
            self._idempotency_cache[cache_key] = result
        return result
