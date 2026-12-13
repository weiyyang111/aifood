"""原文证据一致性审计：逐条核对 knowledge_items.evidence_text 是否能在所属 chunk 中定位。

用法：
    .venv\\Scripts\\python.exe scripts\\evidence_audit.py
"""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

KB_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KB_ROOT / "src"))

from kb.llm_extractor import verify_evidence_in_chunk  # noqa: E402


def main() -> None:
    db_path = KB_ROOT / "05_database" / "food_knowledge.db"
    chunks_path = KB_ROOT / "03_chunks" / "chunks.jsonl"
    if not db_path.exists():
        raise SystemExit(f"数据库不存在: {db_path}")

    chunks: dict[str, str] = {}
    if chunks_path.exists():
        for line in chunks_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                c = json.loads(line)
                chunks[c["chunk_id"]] = c["content"]

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    rows = [dict(r) for r in conn.execute(
        "SELECT id, item_uid, type, title, evidence_text, source_chunk_id, evidence_type "
        "FROM knowledge_items"
    )]
    conn.close()

    bad = []
    for r in rows:
        if not verify_evidence_in_chunk(r["evidence_text"], chunks.get(r["source_chunk_id"], "")):
            bad.append(r)

    print(f"知识条目总数: {len(rows)}")
    print(f"证据可在原文块定位: {len(rows) - len(bad)} ({(1 - len(bad) / max(len(rows), 1)) * 100:.2f}%)")
    print(f"证据无法定位: {len(bad)}")
    for r in bad:
        print(f"  - {r['item_uid']} [{r['type']}] {r['title'][:48]}")
        print(f"    evidence: {str(r['evidence_text'])[:80]}")
        print(f"    chunk: {r['source_chunk_id']} | evidence_type: {r['evidence_type']}")


if __name__ == "__main__":
    main()
