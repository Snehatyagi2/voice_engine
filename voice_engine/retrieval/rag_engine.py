"""Tenant-scoped RAG retrieval engine with source attribution."""
from typing import Any
from uuid import UUID

from pydantic import BaseModel


class RetrievedChunk(BaseModel):
    source_id: str
    document_id: str
    content: str
    score: float = 0.0


class KnowledgeRetriever:
    """Retrieves knowledge chunks strictly scoped to organization_id and knowledge_base_id."""

    def __init__(self, chunk_repo: Any | None = None) -> None:
        self._chunk_repo = chunk_repo
        self._in_memory_chunks: list[dict[str, Any]] = []

    def index_in_memory(
        self,
        *,
        organization_id: UUID,
        knowledge_base_id: UUID,
        document_id: UUID,
        chunks: list[str],
    ) -> None:
        for idx, text in enumerate(chunks):
            self._in_memory_chunks.append({
                "organization_id": str(organization_id),
                "knowledge_base_id": str(knowledge_base_id),
                "document_id": str(document_id),
                "chunk_index": idx,
                "content": text,
                "is_active": True,
            })

    def invalidate_document(self, organization_id: UUID, document_id: UUID) -> None:
        org_str, doc_str = str(organization_id), str(document_id)
        for item in self._in_memory_chunks:
            if item["organization_id"] == org_str and item["document_id"] == doc_str:
                item["is_active"] = False

    def retrieve(
        self,
        organization_id: UUID,
        query: str,
        *,
        knowledge_base_id: UUID | None = None,
        top_k: int = 3,
    ) -> list[RetrievedChunk]:
        org_str = str(organization_id)
        kb_str = str(knowledge_base_id) if knowledge_base_id else None

        candidates: list[dict[str, Any]]
        if self._chunk_repo is not None:
            filters: dict[str, Any] = {"is_active": True}
            if kb_str:
                filters["knowledge_base_id"] = kb_str
            candidates = self._chunk_repo.list(organization_id, filters=filters, limit=200)
        else:
            candidates = [
                c for c in self._in_memory_chunks
                if c["organization_id"] == org_str
                and c["is_active"]
                and (kb_str is None or c["knowledge_base_id"] == kb_str)
            ]

        query_terms = {t.lower() for t in query.split() if len(t) > 2}
        scored: list[RetrievedChunk] = []
        for item in candidates:
            content = item.get("content", "")
            content_lower = content.lower()
            hits = sum(1 for term in query_terms if term in content_lower)
            if hits > 0 or not query_terms:
                scored.append(RetrievedChunk(
                    source_id=f"{item.get('document_id')}:{item.get('chunk_index', 0)}",
                    document_id=str(item.get("document_id")),
                    content=content,
                    score=float(hits) / max(1, len(query_terms)),
                ))
        scored.sort(key=lambda r: r.score, reverse=True)
        return scored[:top_k]
