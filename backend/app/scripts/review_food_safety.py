"""Auditable human sign-off CLI for food-safety critical science articles (Chapter 7.3)."""

from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, timezone
import json
import sys

from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
import app.core.database as db_mod
from app.models.knowledge import KnowledgeChunk, ScienceArticle


async def list_food_safety_articles(session: AsyncSession) -> list[ScienceArticle]:
    """Return all `food_safety_critical` articles ordered by ID."""
    stmt = (
        select(ScienceArticle)
        .where(ScienceArticle.safety_level == "food_safety_critical")
        .order_by(ScienceArticle.id.asc())
    )
    return list((await session.scalars(stmt)).all())


async def approve_food_safety_articles(
    session: AsyncSession,
    article_ids: list[int],
    reviewer: str,
) -> list[int]:
    """Approve specified food_safety_critical articles with explicit reviewer signature & sync RAG chunk."""
    clean_reviewer = reviewer.strip()
    if not clean_reviewer:
        raise ValueError("审核人姓名（--reviewer）不能为空，严禁无签署直接上架食安内容")

    if not article_ids:
        return []

    stmt = select(ScienceArticle).where(
        ScienceArticle.id.in_(article_ids),
        ScienceArticle.safety_level == "food_safety_critical",
    )
    articles = list((await session.scalars(stmt)).all())
    if not articles:
        return []

    is_postgres = session.bind is not None and session.bind.dialect.name == "postgresql"
    zero_vec_literal = "[" + ",".join(["0"] * 1024) + "]"
    now = datetime.now(timezone.utc)
    approved_ids: list[int] = []

    for art in articles:
        art.review_status = "approved"
        art.reviewed_by = clean_reviewer
        art.reviewed_at = now
        approved_ids.append(art.id)

        chunk_body = (
            f"{art.one_line_conclusion}\n"
            f"{art.scientific_principle}\n"
            f"{art.correct_method}\n"
            f"限制与例外：{art.exceptions_and_limits or ''}"
        ).strip()
        meta = {"library_type": art.library_type, "safety_level": "food_safety_critical", "reviewed_by": clean_reviewer}

        existing = await session.scalar(
            select(KnowledgeChunk).where(
                KnowledgeChunk.source_type == "food_safety",
                KnowledgeChunk.source_id == art.id,
            )
        )
        if existing is not None:
            existing.title = art.title[:160]
            existing.chunk_text = chunk_body
            existing.metadata_json = meta
            existing.review_status = "approved"
        elif is_postgres:
            await session.execute(
                text(
                    """
                    INSERT INTO knowledge_chunks (
                        source_type, source_id, title, chunk_text, metadata, embedding, review_status
                    ) VALUES (
                        'food_safety', :source_id, :title, :chunk_text, CAST(:metadata AS jsonb), CAST(:embedding AS vector), 'approved'
                    )
                    """
                ),
                {
                    "source_id": art.id,
                    "title": art.title[:160],
                    "chunk_text": chunk_body,
                    "metadata": json.dumps(meta, ensure_ascii=False),
                    "embedding": zero_vec_literal,
                },
            )
        else:
            session.add(
                KnowledgeChunk(
                    source_type="food_safety",
                    source_id=art.id,
                    title=art.title[:160],
                    chunk_text=chunk_body,
                    metadata_json=meta,
                    embedding=None,
                    review_status="approved",
                )
            )

    await session.commit()
    return approved_ids


async def revoke_food_safety_articles(
    session: AsyncSession,
    article_ids: list[int],
) -> list[int]:
    """Revert food_safety_critical articles back to `draft` and remove their RAG chunks."""
    if not article_ids:
        return []

    stmt = select(ScienceArticle).where(
        ScienceArticle.id.in_(article_ids),
        ScienceArticle.safety_level == "food_safety_critical",
    )
    articles = list((await session.scalars(stmt)).all())
    revoked_ids: list[int] = []
    for art in articles:
        art.review_status = "draft"
        art.reviewed_by = None
        art.reviewed_at = None
        revoked_ids.append(art.id)

    if revoked_ids:
        await session.execute(
            delete(KnowledgeChunk).where(
                KnowledgeChunk.source_type.in_(["food_safety", "science_article"]),
                KnowledgeChunk.source_id.in_(revoked_ids),
            )
        )
    await session.commit()
    return revoked_ids


async def _run_cli(args: argparse.Namespace) -> int:
    if args.database_url != settings.DATABASE_URL:
        db_mod.configure_database(args.database_url)

    async with db_mod.AsyncSessionLocal() as session:
        if args.list:
            articles = await list_food_safety_articles(session)
            print(f"Found {len(articles)} food_safety_critical articles:")
            for art in articles:
                print(
                    f"  [id={art.id}] status={art.review_status} reviewed_by={art.reviewed_by or '-'} "
                    f"| {art.title} (ref: {art.source_reference or '-'})"
                )
            return 0

        if args.approve or args.approve_all:
            if not args.reviewer or not args.reviewer.strip():
                print("[ERROR] 必须通过 --reviewer 提供审核人姓名", file=sys.stderr)
                return 2
            if args.approve_all:
                target_ids = [a.id for a in await list_food_safety_articles(session)]
            else:
                target_ids = [int(x.strip()) for x in args.ids.split(",") if x.strip().isdigit()]
            approved = await approve_food_safety_articles(session, target_ids, args.reviewer)
            print(f"[APPROVED] reviewer={args.reviewer.strip()} ids={approved}")
            return 0

        if args.revoke:
            target_ids = [int(x.strip()) for x in args.ids.split(",") if x.strip().isdigit()]
            revoked = await revoke_food_safety_articles(session, target_ids)
            print(f"[REVOKED] ids={revoked} reverted to draft")
            return 0

    print("请指定操作：--list / --approve --ids 1,2 --reviewer 姓名 / --approve-all --reviewer 姓名 / --revoke --ids 1,2")
    return 1


def main() -> None:
    parser = argparse.ArgumentParser(description="食安红线科普文章人工复核签署工具")
    parser.add_argument("--list", action="store_true", help="列出全部食安红线文章及审核状态")
    parser.add_argument("--approve", action="store_true", help="签署批准指定 --ids 上架")
    parser.add_argument("--approve-all", action="store_true", help="签署批准全部食安红线文章上架")
    parser.add_argument("--revoke", action="store_true", help="撤回指定 --ids 回 draft 状态")
    parser.add_argument("--ids", type=str, default="", help="逗号分隔的 article_id，例如 45,46")
    parser.add_argument("--reviewer", type=str, default="", help="复核签署人姓名（必填）")
    parser.add_argument("--database-url", type=str, default=settings.DATABASE_URL)
    args = parser.parse_args()
    sys.exit(asyncio.run(_run_cli(args)))


if __name__ == "__main__":
    main()
