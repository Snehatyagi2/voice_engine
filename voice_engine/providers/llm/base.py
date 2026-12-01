"""Streaming LLM protocol for low-latency voice turns."""
from collections.abc import AsyncIterator
from typing import Any, Protocol

from pydantic import BaseModel


class LLMStreamChunk(BaseModel):
    text: str
    is_sentence_end: bool = False
    is_final: bool = False
    ttft_ms: float | None = None
    tool_calls: list[dict[str, Any]] = []


class StreamingLLMProvider(Protocol):
    @property
    def name(self) -> str: ...

    @property
    def is_sandbox(self) -> bool: ...

    async def stream_response(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        temperature: float = 0.4,
        max_tokens: int = 250,
    ) -> AsyncIterator[LLMStreamChunk]: ...
