"""Bridge between Voice Engine and existing Nexus LLMProvider infrastructure."""
import re
import time
from collections.abc import AsyncIterator
from typing import Any

from voice_engine.providers.llm.base import LLMStreamChunk

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?।])\s+")


def split_sentences_for_tts(text: str) -> list[str]:
    """Split generated text into speakable sentence chunks (supports English & Hindi danda '।')."""
    parts = [p.strip() for p in _SENTENCE_SPLIT_RE.split(text.strip()) if p.strip()]
    return parts or ([text.strip()] if text.strip() else [])


class NexusVoiceLLMAdapter:
    """Reuses backend/app/services/llm/factory.py (Gemini + OpenAI fallback + quota)
    with a deterministic sandbox fallback when no LLM API keys are configured."""

    def __init__(self, llm_provider: Any | None = None) -> None:
        self._provider = llm_provider
        self._sandbox_mode = False
        if self._provider is None:
            try:
                from app.services.llm.factory import get_default_llm_provider

                candidate = get_default_llm_provider()
                if getattr(candidate, "is_configured", False):
                    self._provider = candidate
                else:
                    self._sandbox_mode = True
            except Exception:
                self._sandbox_mode = True

    @property
    def name(self) -> str:
        if self._sandbox_mode or self._provider is None:
            return "SANDBOX_LLM"
        return getattr(self._provider, "name", "NEXUS_LLM")

    @property
    def is_sandbox(self) -> bool:
        return self._sandbox_mode or self._provider is None

    async def stream_response(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        temperature: float = 0.4,
        max_tokens: int = 250,
    ) -> AsyncIterator[LLMStreamChunk]:
        t0 = time.monotonic()
        if self.is_sandbox:
            last_user = next((m["content"] for m in reversed(messages) if m.get("role") == "user"), "")
            reply = (
                "Thank you for sharing that. I can help answer questions about our approved products "
                "or check calendar availability for a quick introduction."
            )
            if "price" in last_user.lower() or "cost" in last_user.lower():
                reply = "Let me check our approved pricing catalog for you right away."
            elif "stop" in last_user.lower() or "opt out" in last_user.lower() or "do not call" in last_user.lower():
                reply = "Understood. I am removing your number from our calling list immediately. Have a good day."
            yield LLMStreamChunk(
                text=reply,
                is_sentence_end=True,
                is_final=True,
                ttft_ms=(time.monotonic() - t0) * 1000.0,
            )
            return

        from app.services.llm.models import LLMMessage

        converted = [LLMMessage(role=m["role"], content=m["content"]) for m in messages]
        resp = await self._provider.generate_text(
            converted,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        ttft = (time.monotonic() - t0) * 1000.0
        sentences = split_sentences_for_tts(resp.text)
        for idx, sentence in enumerate(sentences):
            is_last = idx == len(sentences) - 1
            yield LLMStreamChunk(
                text=sentence,
                is_sentence_end=True,
                is_final=is_last,
                ttft_ms=ttft if idx == 0 else None,
            )
