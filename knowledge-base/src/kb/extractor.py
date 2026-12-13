"""PDF 原始内容逐页提取模块（支持断点续传、文字块坐标/字体字号、图片图注、表格、SHA256）。"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pymupdf

from .checkpoint import CheckpointManager
from .pdf_analyzer import compute_sha256


CAPTION_RE = re.compile(r"^(?:图|圖|表|I|■)\s*[\d\.\-:：]*\s*.{2,40}$")
PRINTED_PAGE_TOP_RE = re.compile(r"^(\d{1,4})\s+(.+)$")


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


def _resolve_chapter_path(toc: list[list[Any]], pdf_page: int, raw_text: str) -> str:
    """根据目录书签或页内章标题解析当前章节路径。"""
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

    for ln in raw_text.splitlines()[:6]:
        if "chapter" in ln.lower() or "章" in ln:
            return ln.strip()[:80]
    return "正文"


def _detect_captions(blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    captions: list[dict[str, Any]] = []
    for b in blocks:
        first_line = b["text"].splitlines()[0].strip()
        if CAPTION_RE.match(first_line) or ("[图片]" in b["text"]) or ("[圖片]" in b["text"]):
            captions.append({"bbox": b["bbox"], "caption": first_line[:80]})
    return captions


def _infer_printed_page(pdf_page: int, raw_text: str, toc_offset: int | None) -> int | None:
    if toc_offset is not None:
        val = pdf_page - toc_offset
        return val if val >= 1 else None
    lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
    if lines:
        if lines[0].isdigit() and 1 <= int(lines[0]) <= 1500:
            return int(lines[0])
        m = PRINTED_PAGE_TOP_RE.match(lines[0])
        if m and m.group(1).isdigit() and 1 <= int(m.group(1)) <= 1500:
            return int(m.group(1))
        if lines[-1].isdigit() and 1 <= int(lines[-1]) <= 1500:
            return int(lines[-1])
    return None


def extract_pages(
    pdf_path: Path,
    raw_dir: Path,
    book_id: str,
    pages_to_extract: list[int] | None = None,
    resume: bool = True,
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

    # 推导 TOC 印刷页偏移
    toc_offset = None
    for entry in toc:
        if len(entry) >= 3 and str(entry[1]).strip().isdigit():
            toc_offset = int(entry[2]) - int(str(entry[1]).strip())
            break

    target_pages = pages_to_extract if pages_to_extract else list(range(1, total_pages + 1))
    target_pages = [p for p in target_pages if 1 <= p <= total_pages]

    # 如果已有 pages.jsonl 且 resume=True，先加载已完成页面以保证输出顺序完整
    existing_by_page: dict[int, dict[str, Any]] = {}
    if resume and pages_jsonl.exists():
        for line in pages_jsonl.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rec = json.loads(line)
                existing_by_page[int(rec["pdf_page"])] = rec

    for pno in target_pages:
        if resume and ckpt.is_done(pno) and pno in existing_by_page:
            continue

        page = doc[pno - 1]
        raw_text = page.get_text("text") or ""
        blocks = _extract_blocks_with_fonts(page)
        chapter_path = _resolve_chapter_path(toc, pno, raw_text)
        captions = _detect_captions(blocks)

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
            "printed_page": _infer_printed_page(pno, raw_text, toc_offset),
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
        ckpt.mark_done(pno, {"char_count": record["char_count"]})

    doc.close()

    ordered_records = [existing_by_page[p] for p in sorted(existing_by_page.keys())]
    with open(pages_jsonl, "w", encoding="utf-8") as f:
        for rec in ordered_records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    md_parts = [f"# 原始全文提取 ({book_id})\n\n- 来源：`{pdf_path}`\n- SHA256：`{sha256}`\n"]
    for rec in ordered_records:
        md_parts.append(
            f"\n---\n## PDF 第 {rec['pdf_page']} 页（印刷页：{rec['printed_page'] or '未知'}）| {rec['chapter_path']}\n\n"
            f"{rec['raw_text'].strip()}\n"
        )
    fulltext_md.write_text("".join(md_parts), encoding="utf-8")

    return ordered_records
