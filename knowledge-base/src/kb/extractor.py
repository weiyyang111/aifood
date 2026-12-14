"""PDF 原始内容逐页提取模块（支持断点续传、跨页章节继承、真实印刷页码回标、块坐标/字体/表格/SHA256）。"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pymupdf

from .checkpoint import CheckpointManager
from .pdf_analyzer import compute_sha256


CAPTION_RE = re.compile(r"^(?:图|圖|表|I|■)\s*[\d\.\-:：]*\s*.{2,40}$")
# 匹配原书页眉/页脚中的真实印刷页码，如 "128 |豆科家族"、"土豆| 083"、"084 土豆"、"... | 197"
PIPE_LEFT_PAGE_RE = re.compile(r"^(\d{2,3})\s*[|｜][^-\s]")
PIPE_RIGHT_PAGE_RE = re.compile(r"[^-\|]\s*[|｜]\s*(\d{2,3})\s*$")
LEADING_BOOK_PAGE_RE = re.compile(r"^(0\d{2}|[1-3]\d{2})\s+[\u4e00-\u9fffA-Za-z]{2,14}")

# 匹配 "chapter 2 | 常見蔬菜" 或 "常見蔬菜 | chapter 2"（排除 Markdown 表格分隔符）
CHAPTER_PIPE_A_RE = re.compile(r"chapter\s*(\d+)\s*[|｜]\s*([^\|\n\-]{2,32})", re.IGNORECASE)
CHAPTER_PIPE_B_RE = re.compile(r"([^\|\n\-]{2,32})\s*[|｜]\s*chapter\s*(\d+)", re.IGNORECASE)

KNOWN_CHAPTER_TITLES = [
    ("chapter 1", "chapter 1 · 食用植物：蔬、果、香草和香料"),
    ("食用植物", "chapter 1 · 食用植物：蔬、果、香草和香料"),
    ("chapter 2", "chapter 2 · 常见蔬菜"),
    ("常見蔬菜", "chapter 2 · 常见蔬菜"),
    ("常见蔬菜", "chapter 2 · 常见蔬菜"),
    ("chapter 3", "chapter 3 · 常见果实"),
    ("常見果實", "chapter 3 · 常见果实"),
    ("常见果实", "chapter 3 · 常见果实"),
    ("chapter 4", "chapter 4 · 以植物来调味：香草香料与茶咖啡"),
    ("以植物來調味", "chapter 4 · 以植物来调味：香草香料与茶咖啡"),
    ("以植物来调味", "chapter 4 · 以植物来调味：香草香料与茶咖啡"),
    ("chapter 5", "chapter 5 · 种子：谷子、豆子和坚果"),
    ("種子：", "chapter 5 · 种子：谷子、豆子和坚果"),
    ("种子：", "chapter 5 · 种子：谷子、豆子和坚果"),
]


def _extract_blocks_with_fonts(page: pymupdf.Page) -> list[dict[str, Any]]:
    data = page.get_text("dict")
    results: list[dict[str, Any]] = []
    for block in data.get("blocks", []):
        if block.get("type") != 0:
            continue
        lines_text: list[str] = []
        font_names: set[str] = set()
        font_sizes: list[float] = []
        for line in block.get("lines", []):
            span_texts: list[str] = []
            for span in line.get("spans", []):
                t = span.get("text", "")
                if t:
                    span_texts.append(t)
                if span.get("font"):
                    font_names.add(span["font"])
                if span.get("size"):
                    font_sizes.append(round(float(span["size"]), 1))
            if span_texts:
                lines_text.append("".join(span_texts))
        joined = "\n".join(lines_text).strip()
        if not joined:
            continue
        results.append(
            {
                "bbox": [round(float(x), 2) for x in block.get("bbox", [0, 0, 0, 0])],
                "text": joined,
                "fonts": sorted(font_names),
                "avg_font_size": round(sum(font_sizes) / len(font_sizes), 1) if font_sizes else 0.0,
            }
        )
    return results


def _resolve_chapter_path(
    toc: list[list[Any]],
    pdf_page: int,
    raw_text: str,
    last_chapter: str | None = None,
) -> str:
    """根据目录书签、页内章标题及跨页继承解析当前章节路径。"""
    stack: list[tuple[int, str]] = []
    for entry in toc:
        if len(entry) >= 3:
            lvl, title, pno = int(entry[0]), str(entry[1]).strip(), int(entry[2])
            if pno <= pdf_page:
                while stack and stack[-1][0] >= lvl:
                    stack.pop()
                stack.append((lvl, title))
    if stack:
        return " / ".join(t for _, t in stack)

    # 无内置书签时从页内标题识别（忽略目录索引页）
    if pdf_page <= 11 and ("目" in raw_text or "049 " in raw_text or "095 " in raw_text or "ISBN" in raw_text):
        return "00_封面目录与前置信息"

    for line in raw_text.splitlines():
        s = line.strip()
        if not s or "---" in s:
            continue
        m_a = CHAPTER_PIPE_A_RE.search(s)
        if m_a:
            title_part = re.split(r"[。！？；]|——", m_a.group(2).strip())[0].strip(" ：:’'\"")
            if 1 <= len(title_part) <= 28:
                return f"chapter {m_a.group(1)} · {title_part}"
        m_b = CHAPTER_PIPE_B_RE.search(s)
        if m_b:
            title_part = re.split(r"[。！？；]|——|—", m_b.group(1).strip())[-1].strip(" ：:’'\"")
            if 1 <= len(title_part) <= 28:
                return f"chapter {m_b.group(2)} · {title_part}"

    head_blob = "\n".join(raw_text.splitlines()[:8])
    for kw, canonical_chap in KNOWN_CHAPTER_TITLES:
        if kw.lower() in head_blob.lower():
            return canonical_chap

    if last_chapter:
        return last_chapter
    return "00_封面目录与前置信息" if pdf_page <= 12 else "正文"


def _detect_captions(blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    captions: list[dict[str, Any]] = []
    for b in blocks:
        first_line = b["text"].splitlines()[0].strip()
        if CAPTION_RE.match(first_line) or ("[图片]" in b["text"]) or ("[圖片]" in b["text"]):
            captions.append({"bbox": b["bbox"], "caption": first_line[:80]})
    return captions


def _infer_printed_page(
    pdf_page: int,
    raw_text: str,
    toc_offset: int | None,
    max_printed_page: int = 361,
) -> tuple[int | None, str]:
    """
    返回 (真实纸书印刷页码, 匹配来源)。
    无内置书签时优先提取页内原书印刷页眉（如 '128 |豆科家族' / '土豆| 083'），
    其次兜底 EPUB 页序。
    """
    if toc_offset is not None:
        val = pdf_page - toc_offset
        return (val if val >= 1 else None), "toc_offset"

    for ln in raw_text.splitlines():
        s = ln.strip()
        if not s or "---" in s:
            continue
        for pat in (PIPE_LEFT_PAGE_RE, PIPE_RIGHT_PAGE_RE, LEADING_BOOK_PAGE_RE):
            m = pat.search(s)
            if m:
                val = int(m.group(1))
                if 1 <= val <= max_printed_page:
                    return val, "header_marker"

    lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
    if lines and lines[0].isdigit() and 1 <= int(lines[0]) <= 1500:
        return int(lines[0]), "epub_seq"
    return None, "none"


def count_pages(pdf_path: Path) -> int:
    """只读返回 PDF 物理页数（用于书籍元数据，不修改原文件）。"""
    doc = pymupdf.open(str(pdf_path))
    try:
        return len(doc)
    finally:
        doc.close()


def extract_pages(
    pdf_path: Path,
    raw_dir: Path,
    book_id: str,
    pages_to_extract: list[int] | None = None,
    resume: bool = True,
    primary_toc_offset: int = 10,
) -> list[dict[str, Any]]:
    """逐页提取 PDF 原始内容至 01_raw/pages.jsonl、fulltext.md、toc.json（支持断点续传）。"""
    pdf_path = Path(pdf_path)
    raw_dir = Path(raw_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    images_dir = raw_dir / "images"
    images_dir.mkdir(parents=True, exist_ok=True)

    pages_jsonl = raw_dir / "pages.jsonl"
    fulltext_md = raw_dir / "fulltext.md"
    toc_json = raw_dir / "toc.json"
    ckpt = CheckpointManager(raw_dir / "checkpoint_extract.json")

    sha256 = compute_sha256(pdf_path)
    doc = pymupdf.open(str(pdf_path))
    total_pages = len(doc)
    toc = doc.get_toc()
    toc_json.write_text(json.dumps(toc, ensure_ascii=False, indent=2), encoding="utf-8")

    toc_offset = None
    for entry in toc:
        if len(entry) >= 3 and str(entry[1]).strip().isdigit():
            toc_offset = int(entry[2]) - int(str(entry[1]).strip())
            break

    target_pages = pages_to_extract if pages_to_extract else list(range(1, total_pages + 1))
    target_pages = [p for p in target_pages if 1 <= p <= total_pages]

    existing_by_page: dict[int, dict[str, Any]] = {}
    if resume and pages_jsonl.exists():
        for line in pages_jsonl.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rec = json.loads(line)
                existing_by_page[int(rec["pdf_page"])] = rec

    last_chapter: str | None = None

    for pno in target_pages:
        if resume and ckpt.is_done(pno) and pno in existing_by_page:
            last_chapter = existing_by_page[pno].get("chapter_path") or last_chapter
            continue

        page = doc[pno - 1]
        raw_text = page.get_text("text") or ""
        blocks = _extract_blocks_with_fonts(page)
        chapter_path = _resolve_chapter_path(toc, pno, raw_text, last_chapter=last_chapter)
        if chapter_path and chapter_path != "正文":
            last_chapter = chapter_path

        captions = _detect_captions(blocks)
        printed_page, printed_source = _infer_printed_page(pno, raw_text, toc_offset)
        primary_scan_pdf_page = (
            printed_page + primary_toc_offset
            if (printed_page is not None and printed_source in ("toc_offset", "header_marker"))
            else None
        )

        images_meta: list[dict[str, Any]] = []
        for img_idx, img in enumerate(page.get_images(full=True), start=1):
            xref = img[0]
            images_meta.append(
                {
                    "image_id": f"{book_id}-p{pno:03d}-img{img_idx}",
                    "xref": xref,
                    "width": img[2],
                    "height": img[3],
                    "related_captions": captions,
                }
            )

        tables_data: list[dict[str, Any]] = []
        try:
            found_tables = page.find_tables()
            if found_tables and found_tables.tables:
                for t_idx, tbl in enumerate(found_tables.tables, start=1):
                    tables_data.append(
                        {
                            "table_index": t_idx,
                            "bbox": [round(float(v), 2) for v in tbl.bbox],
                            "rows": tbl.extract(),
                        }
                    )
        except Exception:
            pass

        record = {
            "book_id": book_id,
            "pdf_page": pno,
            "printed_page": printed_page,
            "printed_page_source": printed_source,
            "primary_scan_pdf_page": primary_scan_pdf_page,
            "chapter_path": chapter_path,
            "raw_text": raw_text,
            "char_count": len(raw_text.strip()),
            "blocks": blocks,
            "images": images_meta,
            "captions": captions,
            "tables": tables_data,
            "source_file": str(pdf_path),
            "source_sha256": sha256,
        }
        existing_by_page[pno] = record
        ckpt.mark_done(pno, {"char_count": record["char_count"], "printed_page": printed_page})

    doc.close()

    ordered_records = [existing_by_page[p] for p in sorted(existing_by_page.keys())]
    with open(pages_jsonl, "w", encoding="utf-8") as f:
        for rec in ordered_records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    md_parts = [f"# 原始全文提取 ({book_id})\n\n- 来源：`{pdf_path}`\n- SHA256：`{sha256}`\n"]
    for rec in ordered_records:
        scan_note = f" / 原版扫描PDF p.{rec['primary_scan_pdf_page']}" if rec.get("primary_scan_pdf_page") else ""
        md_parts.append(
            f"\n---\n## PDF 第 {rec['pdf_page']} 页（印刷页：{rec['printed_page'] or '未知'}{scan_note}）| {rec['chapter_path']}\n\n"
            f"{rec['raw_text'].strip()}\n"
        )
    fulltext_md.write_text("".join(md_parts), encoding="utf-8")

    return ordered_records
