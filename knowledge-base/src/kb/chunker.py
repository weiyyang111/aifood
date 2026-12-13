"""语义分块模块：300~800字（科学原理放宽至1200字）、50~100字重叠、前后指针与溯源元数据。"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any


PRINCIPLE_HINT_RE = re.compile(r"淀粉|糊化|蛋白质|酵素|酶|胶原|美拉德|焦糖化|果胶|叶绿素|花青素|硫化物|龙葵素|细胞壁")
INGREDIENT_HINTS = [
    "土豆", "马铃薯", "西红柿", "番茄", "洋葱", "大蒜", "蒜", "葱", "姜", "胡萝卜", "白萝卜", "萝卜",
    "黄瓜", "菠菜", "西兰花", "青花菜", "大白菜", "白菜", "茄子", "豆角", "四季豆", "芹菜", "莲藕",
    "山药", "苦瓜", "南瓜", "玉米", "辣椒", "青椒", "香菇", "蘑菇", "木耳", "豆腐", "大豆", "黄豆",
    "小麦", "面粉", "大米", "燕麦", "花生", "苹果", "梨", "香蕉", "柑橘", "柠檬",
]
TOPIC_HINTS = ["淀粉", "果胶", "蛋白质", "酵素", "氧化", "褐变", "储存", "低温", "烹饪", "营养", "风味", "毒素", "酸度"]


def _detect_entities(text: str, candidates: list[str]) -> list[str]:
    return [c for c in candidates if c in text]


def _split_long_paragraph(para: str, max_len: int) -> list[str]:
    if len(para) <= max_len:
        return [para]
    sentences = re.split(r"(?<=[。！？；])", para)
    pieces: list[str] = []
    buf = ""
    for sent in sentences:
        if not sent:
            continue
        if len(buf) + len(sent) <= max_len:
            buf += sent
        else:
            if buf:
                pieces.append(buf)
            buf = sent
    if buf:
        pieces.append(buf)
    return pieces


def build_chunks(
    cleaned_pages: list[dict[str, Any]],
    chunks_dir: Path,
    book_id: str,
    target_min: int = 300,
    target_max: int = 800,
    principle_max: int = 1200,
    overlap_chars: int = 80,
) -> list[dict[str, Any]]:
    """从清洗后的页面生成带完整上下文追溯与前后链指针的 03_chunks/chunks.jsonl。"""
    chunks_dir = Path(chunks_dir)
    chunks_dir.mkdir(parents=True, exist_ok=True)

    # 先按段落展开并保留每段来源页码
    para_stream: list[dict[str, Any]] = []
    for p in cleaned_pages:
        text = p.get("cleaned_text", "").strip()
        if not text:
            continue
        for para in text.split("\n\n"):
            para = para.strip()
            if not para:
                continue
            limit = principle_max if PRINCIPLE_HINT_RE.search(para) else target_max
            for piece in _split_long_paragraph(para, limit):
                para_stream.append(
                    {
                        "text": piece,
                        "pdf_page": p["pdf_page"],
                        "printed_page": p.get("printed_page"),
                        "chapter_path": p.get("chapter_path", "正文"),
                        "quality_flags": list(p.get("quality_flags", [])),
                    }
                )

    raw_chunks: list[dict[str, Any]] = []
    buf_texts: list[str] = []
    buf_len = 0
    buf_pdf_pages: list[int] = []
    buf_printed_pages: list[int] = []
    buf_flags: set[str] = set()
    current_chapter = para_stream[0]["chapter_path"] if para_stream else "正文"

    def flush_chunk() -> None:
        nonlocal buf_texts, buf_len, buf_pdf_pages, buf_printed_pages, buf_flags
        if not buf_texts:
            return
        content = "\n\n".join(buf_texts).strip()
        if not content:
            return
        idx = len(raw_chunks) + 1
        chunk_id = f"{book_id}_{idx:06d}"
        content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()[:16]
        raw_chunks.append(
            {
                "chunk_id": chunk_id,
                "book_id": book_id,
                "chapter_path": current_chapter,
                "pdf_pages": sorted(set(buf_pdf_pages)),
                "printed_pages": sorted(set(buf_printed_pages)),
                "content": content,
                "char_count": len(content),
                "content_hash": content_hash,
                "previous_chunk": None,
                "next_chunk": None,
                "quality_flags": sorted(buf_flags),
                "ingredients": _detect_entities(content, INGREDIENT_HINTS),
                "topics": _detect_entities(content, TOPIC_HINTS),
            }
        )
        # 计算 50~100 字重叠尾部，供下一块衔接
        tail = content[-overlap_chars:] if len(content) > overlap_chars and overlap_chars > 0 else ""
        buf_texts = [f"[上接] {tail}"] if tail else []
        buf_len = len(buf_texts[0]) if buf_texts else 0
        buf_pdf_pages = [buf_pdf_pages[-1]] if tail and buf_pdf_pages else []
        buf_printed_pages = [buf_printed_pages[-1]] if tail and buf_printed_pages else []
        buf_flags = set()

    for item in para_stream:
        piece = item["text"]
        chap = item["chapter_path"]
        is_principle = bool(PRINCIPLE_HINT_RE.search(piece))
        max_allowed = principle_max if is_principle else target_max

        # 章节切换且已有足够字数则切块
        if chap != current_chapter and buf_len >= 120:
            flush_chunk()
            current_chapter = chap
        elif chap != current_chapter:
            current_chapter = chap

        if buf_len > 0 and buf_len + len(piece) > max_allowed and buf_len >= target_min:
            flush_chunk()
            current_chapter = chap

        buf_texts.append(piece)
        buf_len += len(piece)
        buf_pdf_pages.append(item["pdf_page"])
        if item["printed_page"] is not None:
            buf_printed_pages.append(item["printed_page"])
        buf_flags.update(item["quality_flags"])

    if buf_texts:
        # 避免最后一块仅剩重叠前缀
        joined_only_overlap = len(buf_texts) == 1 and buf_texts[0].startswith("[上接]")
        if not joined_only_overlap:
            flush_chunk()

    # 填充双向链表指针
    for i, ch in enumerate(raw_chunks):
        ch["previous_chunk"] = raw_chunks[i - 1]["chunk_id"] if i > 0 else None
        ch["next_chunk"] = raw_chunks[i + 1]["chunk_id"] if i + 1 < len(raw_chunks) else None

    out_jsonl = chunks_dir / "chunks.jsonl"
    with open(out_jsonl, "w", encoding="utf-8") as f:
        for ch in raw_chunks:
            f.write(json.dumps(ch, ensure_ascii=False) + "\n")

    return raw_chunks
