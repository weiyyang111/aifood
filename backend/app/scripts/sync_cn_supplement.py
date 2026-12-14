"""Idempotent importer bridging 168 original CN supplement items into `knowledge_chunks` & `ingredients`."""

from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import BACKEND_ROOT, settings
import app.core.database as db_mod
from app.models.knowledge import Ingredient, KnowledgeChunk


DEFAULT_CN_SUPPLEMENT_JSONL = (
    BACKEND_ROOT.parent / "knowledge-base" / "04_structured" / "cn_supplement_28_ingredients.jsonl"
)
CN_SAFETY_SOURCE_ID_OFFSET = 100000


def _compute_cn_uid(item: dict) -> str:
    seed = f"{item.get('source_chunk_id', '')}|{item.get('type', '')}|{item.get('title', '')}"
    return f"CN_SUPP_{hashlib.sha256(seed.encode('utf-8')).hexdigest()[:12]}"


def _build_chunk_text(item: dict) -> str:
    parts: list[str] = [str(item.get("knowledge") or "").strip()]
    mech = str(item.get("scientific_mechanism") or "").strip()
    if mech:
        parts.append(f"科学机制：{mech}")

    params: list[str] = []
    if item.get("temperature"):
        params.append(f"温度 {item['temperature']}")
    if item.get("duration"):
        params.append(f"时长 {item['duration']}")
    if params:
        parts.append("关键参数：" + "，".join(params))

    steps = [str(s).strip() for s in (item.get("operation_steps") or []) if str(s).strip()]
    if steps:
        parts.append("关键步骤：" + "；".join(steps[:3]))

    evidence = str(item.get("evidence_text") or "").strip()
    if evidence:
        parts.append(f"依据：{evidence}")

    return "\n".join(p for p in parts if p)


def _format_safety_summary(safety_items: list[dict]) -> str:
    segments: list[str] = []
    for idx, item in enumerate(safety_items[:3], 1):
        title = str(item.get("title") or "").strip()
        knowledge = str(item.get("knowledge") or "").strip()
        first_sentence = knowledge.split("。")[0].strip() if knowledge else ""
        if first_sentence and len(first_sentence) <= 110:
            segments.append(f"{idx}. {title}：{first_sentence}。")
        elif knowledge:
            segments.append(f"{idx}. {title}：{knowledge[:95].rstrip('，。；')}…")
        else:
            segments.append(f"{idx}. {title}")
    return "【国标/食安提示】" + " ".join(segments)


async def sync_cn_supplement(
    session: AsyncSession,
    jsonl_path: Path = DEFAULT_CN_SUPPLEMENT_JSONL,
    *,
    approve_safety: bool = False,
    reviewer: str | None = None,
) -> dict[str, int]:
    """Import original CN supplement JSONL records into `knowledge_chunks` and enrich 28 ingredients."""
    jsonl_path = Path(jsonl_path)
    if not jsonl_path.exists():
        raise FileNotFoundError(f"未找到中式补充知识库文件: {jsonl_path}")

    clean_reviewer = (reviewer or "").strip()
    if approve_safety and not clean_reviewer:
        raise ValueError("启用 --approve-safety 时必须提供非空审核人姓名（--reviewer）")

    raw_items: list[dict] = [
        json.loads(line)
        for line in jsonl_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if not raw_items:
        raise ValueError(f"中式补充知识库文件为空: {jsonl_path}")

    # 版权硬门控：仅允许导入原创/合规内容，严禁把 unverified 版权书原文导入应用库
    for item in raw_items:
        if item.get("rights_status") != "original":
            raise ValueError(
                f"拒绝导入非原创条目 '{item.get('title', '')}' (rights_status={item.get('rights_status')!r})"
            )

    ing_map: dict[str, Ingredient] = {
        ing.name: ing for ing in (await session.scalars(select(Ingredient))).all()
    }
    missing_ings = sorted(
        {
            str(item["ingredients"][0]).strip()
            for item in raw_items
            if not item.get("ingredients") or str(item["ingredients"][0]).strip() not in ing_map
        }
    )
    if missing_ings:
        raise ValueError(f"以下规范食材未在 ingredients 表中找到，请先运行 seed_kb: {missing_ings}")

    existing_cn_chunks: dict[str, KnowledgeChunk] = {}
    for kc in (await session.scalars(select(KnowledgeChunk))).all():
        meta = kc.metadata_json or {}
        if meta.get("origin") == "cn_supplement" and meta.get("cn_uid"):
            existing_cn_chunks[str(meta["cn_uid"])] = kc

    is_postgres = session.bind is not None and session.bind.dialect.name == "postgresql"
    zero_vec_literal = "[" + ",".join(["0"] * 1024) + "]"
    now_iso = datetime.now(timezone.utc).isoformat()

    stats = {
        "items_read": len(raw_items),
        "normal_approved": 0,
        "safety_draft": 0,
        "safety_approved": 0,
        "ingredients_enriched": 0,
        "inserted": 0,
        "updated": 0,
    }

    per_ing_items: dict[str, list[dict]] = {}

    for item in raw_items:
        ing_name = str(item["ingredients"][0]).strip()
        ing = ing_map[ing_name]
        per_ing_items.setdefault(ing_name, []).append(item)

        cn_uid = _compute_cn_uid(item)
        is_high_risk = item.get("risk_level") == "high_risk"
        source_type = "food_safety" if is_high_risk else "ingredient"
        source_id = (CN_SAFETY_SOURCE_ID_OFFSET + ing.id) if is_high_risk else ing.id
        title = f"{ing_name} · {str(item['title']).strip()}"[:160]
        chunk_text = _build_chunk_text(item)

        existing = existing_cn_chunks.get(cn_uid)
        if is_high_risk:
            if approve_safety:
                review_status = "approved"
            elif existing is not None and existing.review_status == "approved":
                # 保留已人工签署的 approved 状态
                review_status = "approved"
            else:
                review_status = "draft"
        else:
            review_status = "approved"

        if is_high_risk:
            if review_status == "approved":
                stats["safety_approved"] += 1
            else:
                stats["safety_draft"] += 1
        else:
            stats["normal_approved"] += 1

        prev_meta = dict(existing.metadata_json or {}) if existing is not None else {}
        metadata = {
            "origin": "cn_supplement",
            "cn_uid": cn_uid,
            "ingredient_id": ing.id,
            "ingredient_name": ing_name,
            "item_type": item.get("type"),
            "risk_level": item.get("risk_level"),
            "temperature": item.get("temperature"),
            "duration": item.get("duration"),
            "evidence_text": item.get("evidence_text"),
            "source_book": item.get("source_book"),
            "source_chunk_id": item.get("source_chunk_id"),
        }
        if is_high_risk and review_status == "approved":
            if approve_safety:
                metadata["reviewed_by"] = clean_reviewer
                metadata["reviewed_at"] = now_iso
            elif prev_meta.get("reviewed_by"):
                metadata["reviewed_by"] = prev_meta["reviewed_by"]
                if prev_meta.get("reviewed_at"):
                    metadata["reviewed_at"] = prev_meta["reviewed_at"]

        if existing is not None:
            existing.source_type = source_type
            existing.source_id = source_id
            existing.title = title
            existing.chunk_text = chunk_text
            existing.metadata_json = metadata
            existing.review_status = review_status
            stats["updated"] += 1
        elif is_postgres:
            await session.execute(
                text(
                    """
                    INSERT INTO knowledge_chunks (
                        source_type, source_id, title, chunk_text, metadata, embedding, review_status
                    ) VALUES (
                        :source_type, :source_id, :title, :chunk_text, CAST(:metadata AS jsonb), CAST(:embedding AS vector), :review_status
                    )
                    """
                ),
                {
                    "source_type": source_type,
                    "source_id": source_id,
                    "title": title,
                    "chunk_text": chunk_text,
                    "metadata": json.dumps(metadata, ensure_ascii=False),
                    "embedding": zero_vec_literal,
                    "review_status": review_status,
                },
            )
            stats["inserted"] += 1
        else:
            session.add(
                KnowledgeChunk(
                    source_type=source_type,
                    source_id=source_id,
                    title=title,
                    chunk_text=chunk_text,
                    metadata_json=metadata,
                    embedding=None,
                    review_status=review_status,
                )
            )
            stats["inserted"] += 1

    # 反哺 28 种 ingredients 的 safety_notes 与 evidence_sources
    for ing_name, group_items in per_ing_items.items():
        ing = ing_map[ing_name]
        safety_items = [it for it in group_items if it.get("risk_level") == "high_risk"]
        if safety_items and (
            not (ing.safety_notes or "").strip()
            or (ing.safety_notes or "").startswith("【国标/食安提示】")
        ):
            ing.safety_notes = _format_safety_summary(safety_items)

        existing_sources = list(ing.evidence_sources or [])
        seen_ext_ids = {
            str(src.get("external_id"))
            for src in existing_sources
            if isinstance(src, dict) and src.get("external_id")
        }
        # 取该食材的代表性权威来源条目摘要追加到 evidence_sources（按 external_id 幂等去重）
        first_chunk_id = str(group_items[0].get("source_chunk_id") or ing_name)
        ext_id = f"cn_supp_{first_chunk_id}"
        if ext_id not in seen_ext_ids:
            distinct_evidences: list[str] = []
            for it in group_items:
                ev = str(it.get("evidence_text") or "").strip()
                if ev and ev not in distinct_evidences:
                    distinct_evidences.append(ev)
                if len(distinct_evidences) >= 2:
                    break
            existing_sources.append(
                {
                    "external_id": ext_id,
                    "book": str(group_items[0].get("source_book") or ""),
                    "chapter": " | ".join(distinct_evidences),
                }
            )
            ing.evidence_sources = existing_sources
        stats["ingredients_enriched"] += 1

    await session.commit()
    return stats


async def revoke_cn_safety_chunks(session: AsyncSession) -> int:
    """Revert approved `cn_supplement` food_safety chunks back to `draft` without touching ScienceArticle chunks."""
    revoked = 0
    for kc in (
        await session.scalars(
            select(KnowledgeChunk).where(KnowledgeChunk.source_type == "food_safety")
        )
    ).all():
        meta = dict(kc.metadata_json or {})
        if meta.get("origin") == "cn_supplement":
            if kc.review_status != "draft":
                kc.review_status = "draft"
                revoked += 1
            meta.pop("reviewed_by", None)
            meta.pop("reviewed_at", None)
            kc.metadata_json = meta
    await session.commit()
    return revoked


async def _run_cli(
    jsonl_path: Path,
    database_url: str,
    approve_safety: bool,
    reviewer: str | None,
    revoke_safety: bool,
) -> int:
    if database_url != settings.DATABASE_URL:
        db_mod.configure_database(database_url)
    if database_url.startswith("sqlite"):
        await db_mod.init_models(db_mod.engine)

    async with db_mod.AsyncSessionLocal() as session:
        if revoke_safety:
            revoked = await revoke_cn_safety_chunks(session)
            print(f"[CN SUPP REVOKE] Reverted {revoked} food_safety chunks back to draft.")
            return 0
        stats = await sync_cn_supplement(
            session,
            jsonl_path=jsonl_path,
            approve_safety=approve_safety,
            reviewer=reviewer,
        )
        print(f"[CN SUPP SYNC OK] {stats}")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="将 28 种中式食材 168 条国标/科普补充条目幂等同步至应用库")
    parser.add_argument("--jsonl", type=Path, default=DEFAULT_CN_SUPPLEMENT_JSONL)
    parser.add_argument("--database-url", type=str, default=settings.DATABASE_URL)
    parser.add_argument("--approve-safety", action="store_true", help="实名签署批准 43 条高风险食安知识块进入 RAG")
    parser.add_argument("--reviewer", type=str, default="", help="审核人姓名（配合 --approve-safety 必填）")
    parser.add_argument("--revoke-safety", action="store_true", help="将已批准的 cn_supplement 食安知识块撤回为 draft")
    args = parser.parse_args()
    sys.exit(
        asyncio.run(
            _run_cli(
                args.jsonl,
                args.database_url,
                args.approve_safety,
                args.reviewer,
                args.revoke_safety,
            )
        )
    )


if __name__ == "__main__":
    main()
