"""输出知识库管线实测统计（供验收报告与人工抽查使用）。

用法：
    .venv\\Scripts\\python.exe scripts\\pipeline_stats.py
"""

from __future__ import annotations

import json
import sqlite3
import statistics
from pathlib import Path

KB_ROOT = Path(__file__).resolve().parents[1]


def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main() -> None:
    chunks = load_jsonl(KB_ROOT / "03_chunks" / "chunks.jsonl")
    pages = load_jsonl(KB_ROOT / "01_raw" / "pages.jsonl")
    lens = [c["char_count"] for c in chunks]

    print("== 文本与分块 ==")
    print(f"原始页数: {len(pages)}（{pages[0]['pdf_page']} ~ {pages[-1]['pdf_page']}）" if pages else "原始页数: 0")
    print(f"印刷页回标成功: {sum(1 for p in pages if p.get('printed_page'))} / {len(pages)}")
    print(f"语义分块: {len(chunks)}")
    if lens:
        print(f"字数 min/avg/max: {min(lens)} / {statistics.mean(lens):.1f} / {max(lens)}")
        print(f">1200 字块: {sum(1 for x in lens if x > 1200)} | <300 字块: {sum(1 for x in lens if x < 300)}")

    db_path = KB_ROOT / "05_database" / "food_knowledge.db"
    if not db_path.exists():
        print("数据库不存在")
        return
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row

    def scalar(sql: str, *args):
        return conn.execute(sql, args).fetchone()[0]

    print("\n== 数据库 ==")
    table_cnt = scalar("SELECT count(*) FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")
    print(f"表数量: {table_cnt}")
    print(f"knowledge_items: {scalar('SELECT count(*) FROM knowledge_items')}")
    print(f"独立标题数: {scalar('SELECT count(DISTINCT title) FROM knowledge_items')}")
    print("类型分布:")
    for row in conn.execute("SELECT type, count(*) n FROM knowledge_items GROUP BY type ORDER BY n DESC"):
        print(f"  - {row['type']}: {row['n']}")
    high_risk = scalar("SELECT count(*) FROM knowledge_items WHERE risk_level='high_risk'")
    empty_ev = scalar("SELECT count(*) FROM knowledge_items WHERE evidence_text=''")
    derived = scalar("SELECT count(*) FROM knowledge_items WHERE evidence_type='derived'")
    print(f"高风险: {high_risk}")
    print(f"证据为空: {empty_ev}")
    print(f"证据未通过核对(derived): {derived}")
    print(f"页码缺失: {scalar('SELECT count(*) FROM knowledge_items WHERE source_page IS NULL')}")
    mech = scalar("SELECT count(*) FROM knowledge_items WHERE scientific_mechanism IS NOT NULL AND scientific_mechanism != ''")
    print(f"含科学机制: {mech}")
    steps_sql = "SELECT count(*) FROM knowledge_items WHERE operation_steps_json NOT IN ('[]', '')"
    print(f"含操作步骤: {scalar(steps_sql)}")
    print(f"含温度参数: {scalar('SELECT count(*) FROM knowledge_items WHERE temperature IS NOT NULL')}")
    print("证据类型分布:")
    for row in conn.execute("SELECT evidence_type, count(*) n FROM knowledge_items GROUP BY evidence_type"):
        print(f"  - {row['evidence_type']}: {row['n']}")
    print("审核状态分布:")
    for row in conn.execute("SELECT review_status, count(*) n FROM knowledge_items GROUP BY review_status"):
        print(f"  - {row['review_status']}: {row['n']}")

    jobs = conn.execute(
        "SELECT status, count(*) n, sum(prompt_tokens) p, sum(completion_tokens) o, round(sum(estimated_cost_usd),6) cost "
        "FROM extraction_jobs GROUP BY status"
    ).fetchall()
    print("抽取任务:")
    for row in jobs:
        print(f"  - {row['status']}: {row['n']} 条 | 输入 {row['p']} tokens | 输出 {row['o']} tokens | ${row['cost']}")
    conn.close()


if __name__ == "__main__":
    main()
