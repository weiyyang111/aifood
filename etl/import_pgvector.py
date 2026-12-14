#!/usr/bin/env python3
"""
将清洗后的 knowledge_chunks_clean.jsonl + knowledge_embeddings_clean.npy
批量导入 PostgreSQL 16 (pgvector) `knowledge_chunks` 表。

用法：
  # 1. 仅本地校验格式、维度、约束（无需数据库连接）
  python import_pgvector.py --dry-run

  # 2. 实际导入 PostgreSQL（需安装 psycopg[binary]）
  python import_pgvector.py --dsn "postgresql://postgres:password@localhost:5432/shiyoufang"
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np


DEFAULT_DATA_DIR = Path(r"f:\aifood\knowledge_processed")
VALID_SOURCE_TYPES = {"ingredient", "recipe", "science_article", "pairing", "food_safety"}
VALID_REVIEW_STATUS = {"draft", "approved", "archived"}


def format_pgvector(vec: np.ndarray) -> str:
    return "[" + ",".join(f"{float(x):.6f}" for x in vec) + "]"


def validate_and_load(data_dir: Path) -> tuple[list[dict], np.ndarray]:
    jsonl_path = data_dir / "knowledge_chunks_clean.jsonl"
    npy_path = data_dir / "knowledge_embeddings_clean.npy"

    if not jsonl_path.exists() or not npy_path.exists():
        raise FileNotFoundError(f"未找到清洗产物：{jsonl_path} 或 {npy_path}")

    records = [json.loads(line) for line in open(jsonl_path, encoding="utf-8") if line.strip()]
    embeddings = np.load(npy_path)

    if len(records) != embeddings.shape[0]:
        raise ValueError(f"行数不匹配: JSONL={len(records)} vs NPY={embeddings.shape[0]}")
    if embeddings.ndim != 2 or embeddings.shape[1] != 1024:
        raise ValueError(f"向量维度不符 DDL vector(1024): {embeddings.shape}")

    for idx, rec in enumerate(records):
        if rec["embedding_row_idx"] != idx:
            raise ValueError(f"行号未对齐: idx={idx}, embedding_row_idx={rec['embedding_row_idx']}")
        if rec["source_type"] not in VALID_SOURCE_TYPES:
            raise ValueError(f"非法 source_type: {rec['source_type']}")
        if rec["review_status"] not in VALID_REVIEW_STATUS:
            raise ValueError(f"非法 review_status: {rec['review_status']}")
        if len(rec["title"]) > 160:
            raise ValueError(f"title 超出 VARCHAR(160): {len(rec['title'])}")
        if not rec["chunk_text"].strip():
            raise ValueError(f"空 chunk_text: row={idx}")

    return records, embeddings


def _connect_pg(dsn: str):
    """Prefer psycopg (v3), fall back to psycopg2 for local Windows environments."""
    try:
        import psycopg  # type: ignore

        return psycopg.connect(dsn)
    except ImportError:
        try:
            import psycopg2  # type: ignore

            return psycopg2.connect(dsn)
        except ImportError as exc:
            raise RuntimeError("请先安装 psycopg 或 psycopg2: pip install psycopg[binary]") from exc


def import_to_postgres(records: list[dict], embeddings: np.ndarray, dsn: str, batch_size: int = 100) -> None:
    sql = """
        INSERT INTO knowledge_chunks (
            source_type, source_id, title, chunk_text, metadata, embedding, review_status
        ) VALUES (%s, %s, %s, %s, %s::jsonb, %s::vector, %s)
    """

    conn = _connect_pg(dsn)
    inserted = 0
    skipped = 0
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT metadata->>'external_id' FROM knowledge_chunks WHERE metadata ? 'external_id'"
            )
            existing_ext_ids = {str(r[0]) for r in cur.fetchall() if r and r[0]}

            pending_rows: list[tuple] = []
            for rec in records:
                ext_id = str(rec["external_id"])
                if ext_id in existing_ext_ids:
                    skipped += 1
                    continue
                existing_ext_ids.add(ext_id)
                vec_str = format_pgvector(embeddings[rec["embedding_row_idx"]])
                meta = dict(rec["metadata"])
                meta["external_id"] = ext_id
                pending_rows.append(
                    (
                        rec["source_type"],
                        rec["source_id"],
                        rec["title"],
                        rec["chunk_text"],
                        json.dumps(meta, ensure_ascii=False),
                        vec_str,
                        rec["review_status"],
                    )
                )

            for start in range(0, len(pending_rows), batch_size):
                batch = pending_rows[start : start + batch_size]
                cur.executemany(sql, batch)
                inserted += len(batch)
        conn.commit()
    finally:
        conn.close()
    print(f"pgvector 导入完成：新增 {inserted} 条、幂等跳过 {skipped} 条（目标总计 {len(records)} 条）。")


def main() -> None:
    parser = argparse.ArgumentParser(description="导入清洗后的知识块至 PostgreSQL pgvector")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--dsn", type=str, default="")
    parser.add_argument("--dry-run", action="store_true", help="仅校验 DDL 兼容性与向量对齐，不连库")
    args = parser.parse_args()

    records, embeddings = validate_and_load(args.data_dir)
    if args.dry_run or not args.dsn:
        approved = sum(1 for r in records if r["review_status"] == "approved")
        draft = sum(1 for r in records if r["review_status"] == "draft")
        sample_vec_len = len(format_pgvector(embeddings[0]))
        print(f"[DRY-RUN PASS] 校验通过：{len(records)} 条记录，向量矩阵 {embeddings.shape} ({embeddings.dtype})")
        print(f"  - approved={approved}, draft(food_safety)={draft}")
        print(f"  - 单条 pgvector 文本长度示例: {sample_vec_len} chars")
        return

    import_to_postgres(records, embeddings, args.dsn)


if __name__ == "__main__":
    main()
