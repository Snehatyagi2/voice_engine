"""Conversation turn & dialogue state manager."""
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from voice_engine.conversation.agent_config import PublishedAgentConfig
from voice_engine.conversation.prompts import build_voice_system_prompt


class ConversationStage(StrEnum):
    GREETING_AND_DISCLOSURE = "GREETING_AND_DISCLOSURE"
    DISCOVERY = "DISCOVERY"
    QUALIFICATION = "QUALIFICATION"
    OBJECTION_HANDLING = "OBJECTION_HANDLING"
    BOOKING_OR_NEXT_STEP = "BOOKING_OR_NEXT_STEP"
    ESCALATION = "ESCALATION"
    OPT_OUT_CLOSING = "OPT_OUT_CLOSING"
    COMPLETED = "COMPLETED"


_OPT_OUT_PHRASES = (
    "stop calling",
    "do not call",
    "don't call",
    "remove me",
    "take me off",
    "unsubscribe",
    "opt out",
    "mat call karo",
    "band karo",
)

_HUMAN_TRANSFER_PHRASES = (
    "speak to a human",
    "talk to a person",
    "real person",
    "human agent",
    "transfer me",
    "manager",
)


class DialogueState(BaseModel):
    stage: ConversationStage = ConversationStage.GREETING_AND_DISCLOSURE
    active_language: str = "en"
    disclosure_delivered: bool = False
    turns: list[dict[str, str]] = Field(default_factory=list)
    silence_strikes: int = 0


class DialogueManager:
    """Manages turn-by-turn state, language detection, opt-out triggers, and prompt assembly."""

    def __init__(self, agent_config: PublishedAgentConfig, prospect_context: dict[str, Any] | None = None) -> None:
        self.agent = agent_config
        self.prospect_context = prospect_context or {}
        self.state = DialogueState(active_language=agent_config.language.primary_language)

    def detect_opt_out(self, utterance: str) -> bool:
        lower = utterance.lower().strip()
        return any(phrase in lower for phrase in _OPT_OUT_PHRASES)

    def detect_human_request(self, utterance: str) -> bool:
        lower = utterance.lower().strip()
        return any(phrase in lower for phrase in _HUMAN_TRANSFER_PHRASES)

    def detect_language(self, utterance: str) -> str:
        # Check for Devanagari script characters -> Hindi
        if any("\u0900" <= ch <= "\u097f" for ch in utterance):
            return "hi"
        lower = utterance.lower()
        hinglish_markers = ("kya", "hai", "nahi", "haan", "theek", "batao", "karo", "samjha", "kaise")
        if any(f" {w} " in f" {lower} " for w in hinglish_markers):
            return "hinglish"
        return self.state.active_language

    def opening_greeting(self) -> str:
        self.state.disclosure_delivered = True
        greeting = f"{self.agent.identity.greeting} {self.agent.identity.ai_disclosure_wording}".strip()
        self.state.turns.append({"role": "assistant", "content": greeting})
        return greeting

    def build_messages_for_turn(
        self,
        user_utterance: str,
        *,
        retrieved_knowledge: list[dict[str, Any]] | None = None,
    ) -> list[dict[str, str]]:
        if self.agent.language.allow_language_switching:
            detected = self.detect_language(user_utterance)
            if detected in self.agent.language.supported_languages:
                self.state.active_language = detected

        if self.detect_opt_out(user_utterance):
            self.state.stage = ConversationStage.OPT_OUT_CLOSING
        elif self.detect_human_request(user_utterance):
            self.state.stage = ConversationStage.ESCALATION
        elif self.state.stage == ConversationStage.GREETING_AND_DISCLOSURE:
            self.state.stage = ConversationStage.DISCOVERY

        self.state.turns.append({"role": "user", "content": user_utterance})
        system_prompt = build_voice_system_prompt(
            self.agent,
            prospect_context=self.prospect_context,
            retrieved_knowledge=retrieved_knowledge,
            active_language=self.state.active_language,
        )
        # Keep recent 16 turns to bound latency & token budget
        return [{"role": "system", "content": system_prompt}, *self.state.turns[-16:]]

    def record_assistant_reply(self, reply_text: str) -> None:
        self.state.turns.append({"role": "assistant", "content": reply_text})
