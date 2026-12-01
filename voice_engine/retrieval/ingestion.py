"""Document sanitization and chunking for untrusted tenant knowledge uploads."""
import re

_INJECTION_PATTERNS = (
    re.compile(r"(?i)\bignore\s+(all\s+)?(previous|prior|above)\s+instructions\b"),
    re.compile(r"(?i)\byou\s+are\s+now\s+(in\s+)?developer\s+mode\b"),
    re.compile(r"(?i)^\s*(system|assistant|developer)\s*:", re.MULTILINE),
)


def sanitize_untrusted_text(text: str) -> str:
    """Strip common prompt-injection directives from uploaded document text."""
    cleaned = text.replace("\x00", "").strip()
    for pattern in _INJECTION_PATTERNS:
        cleaned = pattern.sub("[REDACTED_DIRECTIVE]", cleaned)
    return cleaned


def chunk_text(text: str, *, chunk_size: int = 600, overlap: int = 80) -> list[str]:
    """Split text into overlapping chunks suitable for low-latency voice RAG."""
    sanitized = sanitize_untrusted_text(text)
    if not sanitized:
        return []
    words = sanitized.split()
    chunks: list[str] = []
    start = 0
    while start < len(words):
        end = min(len(words), start + chunk_size)
        chunks.append(" ".join(words[start:end]))
        if end >= len(words):
            break
        start = max(0, end - overlap)
    return chunks
