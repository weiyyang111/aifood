"""SQLite 数据库仓储层：严格落实第 9.7 节要求的全部 11 张表及审核历史记录。"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .schemas import KnowledgeItemSchema, ReviewStatus


SCHEMA_DDL = """
PRAGMA foreign_keys = ON;

-- 1. 书籍表
CREATE TABLE IF NOT EXISTS books (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    book_id         TEXT NOT NULL UNIQUE,
    title           TEXT NOT NULL,
    file_path       TEXT NOT NULL,
    sha256          TEXT NOT NULL,
    total_pages     INTEGER NOT NULL DEFAULT 0,
    rights_status   TEXT NOT NULL DEFAULT 'unverified',
    created_at      TEXT NOT NULL
);

-- 2. 章节表
CREATE TABLE IF NOT EXISTS chapters (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    book_id         TEXT NOT NULL,
    chapter_path    TEXT NOT NULL,
    start_pdf_page  INTEGER,
    end_pdf_page    INTEGER,
    UNIQUE(book_id, chapter_path)
);

-- 3. 语义分块表
CREATE TABLE IF NOT EXISTS chunks (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    chunk_id        TEXT NOT NULL UNIQUE,
    book_id         TEXT NOT NULL,
    chapter_path    TEXT NOT NULL,
    pdf_pages_json  TEXT NOT NULL DEFAULT '[]',
    printed_pages_json TEXT NOT NULL DEFAULT '[]',
    content         TEXT NOT NULL,
    content_hash    TEXT NOT NULL,
    previous_chunk  TEXT,
    next_chunk      TEXT,
    quality_flags_json TEXT NOT NULL DEFAULT '[]',
    ingredients_json TEXT NOT NULL DEFAULT '[]',
    topics_json     TEXT NOT NULL DEFAULT '[]',
    created_at      TEXT NOT NULL
);

-- 4. 食材表
CREATE TABLE IF NOT EXISTS ingredients (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL UNIQUE,
    category        TEXT,
    created_at      TEXT NOT NULL
);

-- 5. 食材别名表
CREATE TABLE IF NOT EXISTS ingredient_aliases (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    ingredient_id   INTEGER NOT NULL REFERENCES ingredients(id) ON DELETE CASCADE,
    alias           TEXT NOT NULL,
    UNIQUE(ingredient_id, alias)
);

-- 6. 结构化知识条目表（含第10章全部商业版权治理字段）
CREATE TABLE IF NOT EXISTS knowledge_items (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    item_uid        TEXT NOT NULL UNIQUE,
    type            TEXT NOT NULL,
    title           TEXT NOT NULL,
    ingredients_json TEXT NOT NULL DEFAULT '[]',
    aliases_json    TEXT NOT NULL DEFAULT '[]',
    knowledge       TEXT NOT NULL,
    scientific_mechanism TEXT,
    operation_steps_json TEXT NOT NULL DEFAULT '[]',
    conditions_json TEXT NOT NULL DEFAULT '[]',
    exceptions_json TEXT NOT NULL DEFAULT '[]',
    temperature     TEXT,
    duration        TEXT,
    related_ingredients_json TEXT NOT NULL DEFAULT '[]',
    related_principles_json TEXT NOT NULL DEFAULT '[]',
    user_questions_json TEXT NOT NULL DEFAULT '[]',
    keywords_json   TEXT NOT NULL DEFAULT '[]',
    source_book     TEXT NOT NULL DEFAULT '',
    source_page     INTEGER,
    source_chunk_id TEXT NOT NULL,
    evidence_text   TEXT NOT NULL DEFAULT '',
    evidence_type   TEXT NOT NULL DEFAULT 'explicit',
    risk_level      TEXT NOT NULL DEFAULT 'normal',
    rights_status   TEXT NOT NULL DEFAULT 'unverified',
    review_status   TEXT NOT NULL DEFAULT 'pending',
    commercial_publish INTEGER NOT NULL DEFAULT 0,
    content_fingerprint TEXT NOT NULL UNIQUE,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);

-- 7. 知识来源溯源表
CREATE TABLE IF NOT EXISTS knowledge_sources (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    knowledge_item_id INTEGER NOT NULL REFERENCES knowledge_items(id) ON DELETE CASCADE,
    source_book     TEXT NOT NULL,
    source_page     INTEGER,
    source_chunk_id TEXT NOT NULL,
    evidence_text   TEXT NOT NULL,
    evidence_type   TEXT NOT NULL,
    created_at      TEXT NOT NULL
);

-- 8. 食材关系表
CREATE TABLE IF NOT EXISTS ingredient_relations (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    source_ingredient TEXT NOT NULL,
    relation_type   TEXT NOT NULL,
    target_entity   TEXT NOT NULL,
    condition_text  TEXT,
    source_chunk_id TEXT NOT NULL,
    evidence_type   TEXT NOT NULL DEFAULT 'explicit',
    UNIQUE(source_ingredient, relation_type, target_entity, source_chunk_id)
);

-- 9. 科学原理表
CREATE TABLE IF NOT EXISTS scientific_principles (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL UNIQUE,
    mechanism       TEXT NOT NULL,
    related_ingredients_json TEXT NOT NULL DEFAULT '[]',
    source_chunk_id TEXT,
    created_at      TEXT NOT NULL
);

-- 10. 人工审核历史记录表
CREATE TABLE IF NOT EXISTS review_records (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    knowledge_item_id INTEGER NOT NULL REFERENCES knowledge_items(id) ON DELETE CASCADE,
    action          TEXT NOT NULL, -- approve | reject | reextract | edit
    previous_status TEXT,
    new_status      TEXT NOT NULL,
    reviewer        TEXT NOT NULL DEFAULT 'admin',
    comment         TEXT,
    snapshot_json   TEXT,
    created_at      TEXT NOT NULL
);

-- 11. 抽取任务调用日志表（用于成本统计、断点恢复与审计）
CREATE TABLE IF NOT EXISTS extraction_jobs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id          TEXT NOT NULL,
    chunk_id        TEXT NOT NULL,
    model_name      TEXT NOT NULL,
    status          TEXT NOT NULL, -- success | failed | dry_run | skipped
    prompt_tokens   INTEGER NOT NULL DEFAULT 0,
    completion_tokens INTEGER NOT NULL DEFAULT 0,
    estimated_cost_usd REAL NOT NULL DEFAULT 0.0,
    items_extracted INTEGER NOT NULL DEFAULT 0,
    error_message   TEXT,
    created_at      TEXT NOT NULL,
    UNIQUE(job_id, chunk_id)
);
"""


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def compute_item_fingerprint(item: KnowledgeItemSchema) -> str:
    payload = f"{item.type.value}|{item.title.strip()}|{item.knowledge.strip()}|{item.source_chunk_id}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]


class KnowledgeDatabase:
    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_schema()

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(SCHEMA_DDL)
            conn.commit()

    def list_tables(self) -> list[str]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
        return [r["name"] for r in rows]

    def upsert_book(
        self, book_id: str, title: str, file_path: str, sha256: str, total_pages: int, rights_status: str = "unverified"
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO books (book_id, title, file_path, sha256, total_pages, rights_status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(book_id) DO UPDATE SET
                    title=excluded.title,
                    file_path=excluded.file_path,
                    sha256=excluded.sha256,
                    total_pages=MAX(books.total_pages, excluded.total_pages)
                """,
                (book_id, title, file_path, sha256, total_pages, rights_status, _now_iso()),
            )
            conn.commit()

    def upsert_chunks(self, chunks: list[dict[str, Any]]) -> None:
        now = _now_iso()
        chapter_spans: dict[tuple[str, str], list[int]] = {}
        with self.connect() as conn:
            for ch in chunks:
                for pno in ch.get("pdf_pages", []):
                    chapter_spans.setdefault((ch["book_id"], ch["chapter_path"]), []).append(int(pno))
                conn.execute(
                    """
                    INSERT INTO chunks (
                        chunk_id, book_id, chapter_path, pdf_pages_json, printed_pages_json,
                        content, content_hash, previous_chunk, next_chunk,
                        quality_flags_json, ingredients_json, topics_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(chunk_id) DO UPDATE SET
                        content=excluded.content,
                        content_hash=excluded.content_hash,
                        pdf_pages_json=excluded.pdf_pages_json,
                        printed_pages_json=excluded.printed_pages_json,
                        quality_flags_json=excluded.quality_flags_json
                    """,
                    (
                        ch["chunk_id"],
                        ch["book_id"],
                        ch["chapter_path"],
                        json.dumps(ch.get("pdf_pages", []), ensure_ascii=False),
                        json.dumps(ch.get("printed_pages", []), ensure_ascii=False),
                        ch["content"],
                        ch.get("content_hash") or hashlib.sha256(ch["content"].encode("utf-8")).hexdigest()[:16],
                        ch.get("previous_chunk"),
                        ch.get("next_chunk"),
                        json.dumps(ch.get("quality_flags", []), ensure_ascii=False),
                        json.dumps(ch.get("ingredients", []), ensure_ascii=False),
                        json.dumps(ch.get("topics", []), ensure_ascii=False),
                        now,
                    ),
                )
                for ing in ch.get("ingredients", []):
                    conn.execute(
                        "INSERT OR IGNORE INTO ingredients (name, category, created_at) VALUES (?, ?, ?)",
                        (ing, "未分类", now),
                    )
            for (b_id, chap), pnos in chapter_spans.items():
                conn.execute(
                    """
                    INSERT INTO chapters (book_id, chapter_path, start_pdf_page, end_pdf_page)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(book_id, chapter_path) DO UPDATE SET
                        start_pdf_page=MIN(COALESCE(start_pdf_page, excluded.start_pdf_page), excluded.start_pdf_page),
                        end_pdf_page=MAX(COALESCE(end_pdf_page, excluded.end_pdf_page), excluded.end_pdf_page)
                    """,
                    (b_id, chap, min(pnos), max(pnos)),
                )
            conn.commit()

    def insert_knowledge_item(self, item: KnowledgeItemSchema, item_uid: str | None = None) -> int | None:
        fp = compute_item_fingerprint(item)
        uid = item_uid or f"KI_{fp[:12]}"
        now = _now_iso()
        with self.connect() as conn:
            existing = conn.execute("SELECT id FROM knowledge_items WHERE content_fingerprint = ?", (fp,)).fetchone()
            if existing:
                return None

            cur = conn.execute(
                """
                INSERT INTO knowledge_items (
                    item_uid, type, title, ingredients_json, aliases_json, knowledge,
                    scientific_mechanism, operation_steps_json, conditions_json, exceptions_json,
                    temperature, duration, related_ingredients_json, related_principles_json,
                    user_questions_json, keywords_json, source_book, source_page, source_chunk_id,
                    evidence_text, evidence_type, risk_level, rights_status, review_status,
                    commercial_publish, content_fingerprint, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    uid,
                    item.type.value,
                    item.title,
                    json.dumps(item.ingredients, ensure_ascii=False),
                    json.dumps(item.aliases, ensure_ascii=False),
                    item.knowledge,
                    item.scientific_mechanism,
                    json.dumps(item.operation_steps, ensure_ascii=False),
                    json.dumps(item.conditions, ensure_ascii=False),
                    json.dumps(item.exceptions, ensure_ascii=False),
                    item.temperature,
                    item.duration,
                    json.dumps(item.related_ingredients, ensure_ascii=False),
                    json.dumps(item.related_principles, ensure_ascii=False),
                    json.dumps(item.user_questions, ensure_ascii=False),
                    json.dumps(item.keywords, ensure_ascii=False),
                    item.source_book,
                    item.source_page,
                    item.source_chunk_id,
                    item.evidence_text,
                    item.evidence_type.value,
                    item.risk_level.value,
                    item.rights_status.value,
                    item.review_status.value,
                    1 if item.commercial_publish else 0,
                    fp,
                    now,
                    now,
                ),
            )
            item_id = int(cur.lastrowid)

            conn.execute(
                """
                INSERT INTO knowledge_sources (
                    knowledge_item_id, source_book, source_page, source_chunk_id, evidence_text, evidence_type, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item_id,
                    item.source_book,
                    item.source_page,
                    item.source_chunk_id,
                    item.evidence_text,
                    item.evidence_type.value,
                    now,
                ),
            )

            for ing in item.ingredients:
                conn.execute("INSERT OR IGNORE INTO ingredients (name, category, created_at) VALUES (?, ?, ?)", (ing, "待标注", now))
                row = conn.execute("SELECT id FROM ingredients WHERE name = ?", (ing,)).fetchone()
                if row:
                    for al in item.aliases:
                        conn.execute(
                            "INSERT OR IGNORE INTO ingredient_aliases (ingredient_id, alias) VALUES (?, ?)",
                            (row["id"], al),
                        )
                for rel in item.related_ingredients:
                    if rel != ing:
                        conn.execute(
                            """
                            INSERT OR IGNORE INTO ingredient_relations (
                                source_ingredient, relation_type, target_entity, condition_text, source_chunk_id, evidence_type
                            ) VALUES (?, ?, ?, ?, ?, ?)
                            """,
                            (
                                ing,
                                item.type.value,
                                rel,
                                "; ".join(item.conditions) if item.conditions else None,
                                item.source_chunk_id,
                                item.evidence_type.value,
                            ),
                        )

            if item.type.value == "principle" or item.scientific_mechanism:
                pname = item.title if item.type.value == "principle" else (item.related_principles[0] if item.related_principles else item.title)
                conn.execute(
                    """
                    INSERT OR IGNORE INTO scientific_principles (name, mechanism, related_ingredients_json, source_chunk_id, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        pname,
                        item.scientific_mechanism or item.knowledge,
                        json.dumps(item.ingredients, ensure_ascii=False),
                        item.source_chunk_id,
                        now,
                    ),
                )

            conn.commit()
            return item_id

    def review_knowledge_item(
        self,
        item_id: int,
        action: str,
        new_status: ReviewStatus,
        reviewer: str = "reviewer",
        comment: str = "",
        updated_fields: dict[str, Any] | None = None,
    ) -> None:
        now = _now_iso()
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM knowledge_items WHERE id = ?", (item_id,)).fetchone()
            if not row:
                raise ValueError(f"knowledge_items.id={item_id} 不存在")
            prev_status = row["review_status"]

            fields = dict(updated_fields or {})
            fields["review_status"] = new_status.value
            fields["updated_at"] = now

            # 安全门禁：未授权或非 approved 不得开启 commercial_publish
            rights = fields.get("rights_status", row["rights_status"])
            comm = int(fields.get("commercial_publish", row["commercial_publish"]))
            if comm == 1 and (rights not in ("licensed", "original") or new_status != ReviewStatus.APPROVED):
                fields["commercial_publish"] = 0

            set_clause = ", ".join(f"{k} = ?" for k in fields.keys())
            values = list(fields.values()) + [item_id]
            conn.execute(f"UPDATE knowledge_items SET {set_clause} WHERE id = ?", values)

            conn.execute(
                """
                INSERT INTO review_records (
                    knowledge_item_id, action, previous_status, new_status, reviewer, comment, snapshot_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item_id,
                    action,
                    prev_status,
                    new_status.value,
                    reviewer,
                    comment,
                    json.dumps(dict(row), ensure_ascii=False),
                    now,
                ),
            )
            conn.commit()

    def log_extraction_job(
        self,
        job_id: str,
        chunk_id: str,
        model_name: str,
        status: str,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        estimated_cost_usd: float = 0.0,
        items_extracted: int = 0,
        error_message: str | None = None,
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO extraction_jobs (
                    job_id, chunk_id, model_name, status, prompt_tokens, completion_tokens,
                    estimated_cost_usd, items_extracted, error_message, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(job_id, chunk_id) DO UPDATE SET
                    status=excluded.status,
                    prompt_tokens=excluded.prompt_tokens,
                    completion_tokens=excluded.completion_tokens,
                    estimated_cost_usd=excluded.estimated_cost_usd,
                    items_extracted=excluded.items_extracted,
                    error_message=excluded.error_message
                """,
                (
                    job_id,
                    chunk_id,
                    model_name,
                    status,
                    prompt_tokens,
                    completion_tokens,
                    estimated_cost_usd,
                    items_extracted,
                    error_message,
                    _now_iso(),
                ),
            )
            conn.commit()

    def list_knowledge_items(self, review_status: str | None = None) -> list[dict[str, Any]]:
        with self.connect() as conn:
            if review_status and review_status != "all":
                rows = conn.execute(
                    "SELECT * FROM knowledge_items WHERE review_status = ? ORDER BY id ASC", (review_status,)
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM knowledge_items ORDER BY id ASC").fetchall()
        return [dict(r) for r in rows]

    def get_chunk(self, chunk_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM chunks WHERE chunk_id = ?", (chunk_id,)).fetchone()
        return dict(row) if row else None

    def get_review_history(self, item_id: int) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM review_records WHERE knowledge_item_id = ? ORDER BY id DESC", (item_id,)
            ).fetchall()
        return [dict(r) for r in rows]
