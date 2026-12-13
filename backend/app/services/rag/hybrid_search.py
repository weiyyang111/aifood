"""Hybrid knowledge search service (strictly restricted to `review_status == 'approved'`)."""

from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.knowledge import KnowledgeChunk, ScienceArticle

_CLEAN_RE = re.compile(r"[^\w\u4e00-\u9fff]+")


def _extract_tokens(text: str) -> set[str]:
    cleaned = _CLEAN_RE.sub(" ", text.lower()).strip()
    tokens: set[str] = set()
    for part in cleaned.split():
        tokens.add(part)
        if len(part) >= 2:
            for i in range(len(part) - 1):
                tokens.add(part[i : i + 2])
    return tokens


def _lexical_score(query_tokens: set[str], doc_text: str) -> float:
    if not query_tokens or not doc_text:
        return 0.0
    doc_lower = doc_text.lower()
    hits = sum(1 for tok in query_tokens if tok in doc_lower)
    return hits / max(len(query_tokens), 1)


async def search_knowledge(
    db: AsyncSession,
    query_text: str,
    *,
    source_types: list[str] | None = None,
    top_k: int = 5,
) -> list[dict]:
    """Retrieve approved knowledge chunks & science articles ranked by relevance."""
    q_tokens = _extract_tokens(query_text)
    results: list[tuple[float, dict]] = []

    chunk_stmt = select(KnowledgeChunk).where(KnowledgeChunk.review_status == "approved")
    if source_types:
        chunk_stmt = chunk_stmt.where(KnowledgeChunk.source_type.in_(source_types))
    chunks = list((await db.scalars(chunk_stmt)).all())

    for ch in chunks:
        score = _lexical_score(q_tokens, f"{ch.title} {ch.chunk_text}")
        if score > 0 or not q_tokens:
            results.append(
                (
                    score,
                    {
                        "source_type": ch.source_type,
                        "source_id": ch.source_id,
                        "title": ch.title,
                        "snippet": ch.chunk_text[:180],
                    },
                )
            )

    # Also inspect approved science_articles directly if chunks are sparse
    if not source_types or "science_article" in source_types:
        art_stmt = select(ScienceArticle).where(ScienceArticle.review_status == "approved")
        articles = list((await db.scalars(art_stmt)).all())
        existing_keys = {(item["source_type"], item["source_id"]) for _, item in results}
        for art in articles:
            if ("science_article", art.id) in existing_keys:
                continue
            combined = f"{art.title} {art.one_line_conclusion} {art.scientific_principle}"
            score = _lexical_score(q_tokens, combined)
            if score > 0:
                results.append(
                    (
                        score,
                        {
                            "source_type": "science_article",
                            "source_id": art.id,
                            "title": art.title,
                            "snippet": art.one_line_conclusion,
                        },
                    )
                )

    results.sort(key=lambda pair: pair[0], reverse=True)
    return [item for _, item in results[:top_k]]
