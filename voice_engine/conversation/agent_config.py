"""Typed configuration schemas for versioned, multi-tenant AI Voice SDR agents."""
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class AgentIdentityConfig(BaseModel):
    agent_name: str = Field(..., min_length=1, max_length=120)
    agent_role: str = "AI Sales Development Representative"
    company_identity: str = Field(default="", max_length=200)
    personality: str = "Consultative, concise, respectful, and helpful"
    greeting: str = "Hello, this is an AI assistant calling on behalf of our sales team."
    tone: Literal["professional", "warm", "direct", "consultative"] = "professional"
    formality: Literal["formal", "balanced", "conversational"] = "balanced"
    speaking_pace: float = Field(default=1.0, ge=0.75, le=1.35)
    voice_provider: Literal["SANDBOX", "ELEVENLABS", "CARTESIA"] = "SANDBOX"
    voice_id: str = "default-voice"
    ai_disclosure_wording: str = (
        "Before we begin, I want to let you know I am an AI assistant and this call may be recorded."
    )


class AgentLanguageConfig(BaseModel):
    primary_language: Literal["en", "hi", "hinglish"] = "en"
    supported_languages: list[Literal["en", "hi", "hinglish"]] = Field(default_factory=lambda: ["en"])
    allow_language_switching: bool = True
    hinglish_style: Literal["natural_mix", "mostly_english", "mostly_hindi"] = "natural_mix"


class AgentSalesConfig(BaseModel):
    sales_objectives: str = "Qualify prospect fit and book an introductory discovery meeting."
    target_audience: str = ""
    icp_summary: str = ""
    qualification_questions: list[str] = Field(default_factory=list)
    discovery_questions: list[str] = Field(default_factory=list)
    objection_handling: dict[str, str] = Field(default_factory=dict)
    next_step_instructions: str = "Offer available calendar slots and book a meeting if qualified."
    approved_claims: list[str] = Field(default_factory=list)
    product_restrictions: list[str] = Field(default_factory=list)


class AgentCallBehaviorConfig(BaseModel):
    max_duration_seconds: int = Field(default=300, ge=30, le=1800)
    silence_timeout_seconds: float = Field(default=8.0, ge=3.0, le=30.0)
    voicemail_action: Literal["hangup", "leave_message"] = "hangup"
    voicemail_message: str = ""
    max_retries: int = Field(default=2, ge=0, le=5)
    escalation_conditions: list[str] = Field(
        default_factory=lambda: ["customer_requests_human", "complaint_or_hostility", "complex_pricing_exception"]
    )
    business_hours_only: bool = True
    calling_window_start_hour: int = Field(default=9, ge=0, le=23)
    calling_window_end_hour: int = Field(default=20, ge=0, le=23)
    human_transfer_destination: str | None = None


class AgentToolsConfig(BaseModel):
    allow_product_search: bool = True
    allow_price_lookup: bool = True
    allow_lead_qualification: bool = True
    allow_crm_update: bool = True
    allow_calendar_booking: bool = True
    allow_followup: bool = True
    allow_human_transfer: bool = True
    allow_opt_out: bool = True


class PublishedAgentConfig(BaseModel):
    """Immutable published agent snapshot pinned to a call session."""

    agent_id: UUID
    agent_version_id: UUID
    organization_id: UUID
    version_number: int
    published_at: datetime | None = None
    identity: AgentIdentityConfig
    language: AgentLanguageConfig = Field(default_factory=AgentLanguageConfig)
    sales: AgentSalesConfig = Field(default_factory=AgentSalesConfig)
    call_behavior: AgentCallBehaviorConfig = Field(default_factory=AgentCallBehaviorConfig)
    tools: AgentToolsConfig = Field(default_factory=AgentToolsConfig)
