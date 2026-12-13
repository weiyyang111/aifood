"""文本清洗模块：严格忠于原文（绝不猜测补字），处理页眉页脚、断行、跨页段落与质量标记。"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

from opencc import OpenCC


UNIT_PROTECT_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:°C|℃|%|ppm|g|kg|mg|ml|L|分钟|小时|秒)")
SENTENCE_END_CHARS = ("。", "！", "？", "：", "；", "」", "”", ")", "）", ".", "!", "?")
GARBLED_RE = re.compile(r"[\ufffd\x00-\x08\x0b\x0c\x0e-\x1f]")
MULTI_SPACE_RE = re.compile(r"[ \t\u00a0\u3000]+")


def _detect_repeated_headers_footers(pages: list[dict[str, Any]]) -> set[str]:
    """统计高频出现在页首/页尾的重复页眉页脚行。"""
    top_bottom_counts: Counter[str] = Counter()
    for p in pages:
        lines = [ln.strip() for ln in p.get("raw_text", "").splitlines() if ln.strip()]
        if not lines:
            continue
        candidates = set()
        for ln in lines[:2] + lines[-2:]:
            # 去掉孤立页码再比对，避免误杀正文短句（仅长度<=32且高频出现）
            norm = re.sub(r"\d+", "#", ln)
            if 2 <= len(ln) <= 36:
                candidates.add(norm)
        for c in candidates:
            top_bottom_counts[c] += 1

    threshold = max(3, int(len(pages) * 0.25))
    return {pat for pat, cnt in top_bottom_counts.items() if cnt >= threshold}


def _strip_page_artifacts(raw_text: str, repeated_patterns: set[str]) -> tuple[str, list[str]]:
    lines = [ln.rstrip() for ln in raw_text.splitlines()]
    cleaned_lines: list[str] = []
    removed_notes: list[str] = []

    for idx, ln in enumerate(lines):
        s = ln.strip()
        if not s:
            cleaned_lines.append("")
            continue
        # 剔除孤立页码行
        if s.isdigit() and 1 <= int(s) <= 1500 and (idx <= 2 or idx >= len(lines) - 3):
            continue
        # 剔除页首「23 常見蔬菜 | chapter 2」类页眉
        if idx <= 2 and re.match(r"^\d{1,4}\s+.+\|\s*chapter\s*\d+", s, re.IGNORECASE):
            removed_notes.append(s)
            continue
        norm = re.sub(r"\d+", "#", s)
        if (idx <= 2 or idx >= len(lines) - 2) and norm in repeated_patterns:
            removed_notes.append(s)
            continue
        cleaned_lines.append(s)
    return "\n".join(cleaned_lines), removed_notes


def _fix_broken_lines(text: str) -> str:
    """修复 PDF 硬换行：未以句末标点结束且下一行非标题/列表的行合并。"""
    lines = text.splitlines()
    paragraphs: list[str] = []
    buf = ""

    for ln in lines:
        s = MULTI_SPACE_RE.sub(" ", ln).strip()
        if not s:
            if buf:
                paragraphs.append(buf)
                buf = ""
            continue
        # 标题、列表项、图注单独成段
        is_heading_or_item = bool(re.match(r"^(?:[■●•\-]|chapter\s*\d+|I\s+|第.+章|\d+[\.、])", s, re.IGNORECASE))
        if is_heading_or_item:
            if buf:
                paragraphs.append(buf)
                buf = ""
            buf = s
            continue

        if not buf:
            buf = s
        elif buf.endswith(SENTENCE_END_CHARS):
            paragraphs.append(buf)
            buf = s
        else:
            # 英文单词间补空格，中文直接连接
            if re.search(r"[A-Za-z0-9]$", buf) and re.match(r"^[A-Za-z0-9]", s):
                buf = buf + " " + s
            else:
                buf = buf + s

    if buf:
        paragraphs.append(buf)
    return "\n\n".join(paragraphs)


def _normalize_symbols_keep_terms(text: str, cc: OpenCC | None) -> str:
    """清理控制字符并可选执行繁转简（保持中英文专业术语与数值单位不变）。"""
    # 先清理不可见零宽字符，保留 U+FFFD 供质量标记后置检查（不臆测替换）
    cleaned = re.sub(r"[\u200b\u200c\u200d\ufeff]", "", text)
    cleaned = cleaned.replace("•", "·")
    if cc is not None:
        cleaned = cc.convert(cleaned)
    return cleaned.strip()


def clean_pages(
    pages: list[dict[str, Any]],
    cleaned_dir: Path,
    convert_to_simplified: bool = True,
) -> list[dict[str, Any]]:
    """清洗页面文本、跨页拼接半截段落并输出 02_cleaned/cleaned.jsonl 与分章 Markdown。"""
    cleaned_dir = Path(cleaned_dir)
    chapters_dir = cleaned_dir / "chapters"
    cleaned_dir.mkdir(parents=True, exist_ok=True)
    chapters_dir.mkdir(parents=True, exist_ok=True)

    cc = OpenCC("tw2sp") if convert_to_simplified else None
    repeated_patterns = _detect_repeated_headers_footers(pages)

    intermediate: list[dict[str, Any]] = []
    for p in pages:
        raw_text = p.get("raw_text", "")
        stripped_text, removed_headers = _strip_page_artifacts(raw_text, repeated_patterns)
        joined_text = _fix_broken_lines(stripped_text)
        final_text = _normalize_symbols_keep_terms(joined_text, cc)

        flags: list[str] = []
        if p.get("char_count", 0) < 20:
            flags.append("suspected_scan_or_empty")
        if GARBLED_RE.search(raw_text):
            flags.append("suspected_garbled_needs_review")
        if p.get("tables"):
            flags.append("contains_table")
        if p.get("captions"):
            flags.append("contains_figure_caption")
        if not UNIT_PROTECT_RE.findall(final_text) and re.search(r"\d", final_text):
            flags.append("contains_unclassified_numbers")

        intermediate.append(
            {
                "book_id": p["book_id"],
                "pdf_page": p["pdf_page"],
                "printed_page": p.get("printed_page"),
                "chapter_path": _normalize_symbols_keep_terms(p.get("chapter_path", "正文"), cc),
                "cleaned_text": final_text,
                "captions": [
                    {**c, "caption": _normalize_symbols_keep_terms(c["caption"], cc)}
                    for c in p.get("captions", [])
                ],
                "tables_count": len(p.get("tables", [])),
                "removed_headers": removed_headers,
                "quality_flags": flags,
                "merged_from_next_page": False,
                "source_sha256": p.get("source_sha256", ""),
            }
        )

    # 跨页段落合并：若前一页末尾非句末标点且下一页首段连续，将下一页首段首句并入前页或标记续接
    for i in range(len(intermediate) - 1):
        curr = intermediate[i]
        nxt = intermediate[i + 1]
        c_txt = curr["cleaned_text"].strip()
        n_txt = nxt["cleaned_text"].strip()
        if not c_txt or not n_txt:
            continue
        if not c_txt.endswith(SENTENCE_END_CHARS) and "\n\n" in n_txt:
            first_para, rest_para = n_txt.split("\n\n", 1)
            if not re.match(r"^(?:[■●•]|chapter|第.+章)", first_para, re.IGNORECASE):
                curr["cleaned_text"] = c_txt + first_para
                curr["merged_from_next_page"] = True
                curr["quality_flags"].append("cross_page_merged")
                nxt["cleaned_text"] = rest_para.strip()

    cleaned_jsonl = cleaned_dir / "cleaned.jsonl"
    with open(cleaned_jsonl, "w", encoding="utf-8") as f:
        for rec in intermediate:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    # 按章节输出干净 Markdown
    by_chapter: dict[str, list[dict[str, Any]]] = {}
    for rec in intermediate:
        chap = rec["chapter_path"] or "正文"
        by_chapter.setdefault(chap, []).append(rec)

    for idx, (chap, items) in enumerate(by_chapter.items(), start=1):
        safe_name = re.sub(r'[\\/:*?"<>|]+', "_", chap)[:40].strip("_") or f"chapter_{idx}"
        out_md = chapters_dir / f"{idx:02d}_{safe_name}.md"
        parts = [f"# {chap}\n"]
        for it in items:
            parts.append(
                f"\n<!-- pdf_page={it['pdf_page']} printed_page={it['printed_page']} flags={','.join(it['quality_flags'])} -->\n"
                f"{it['cleaned_text']}\n"
            )
        out_md.write_text("".join(parts), encoding="utf-8")

    return intermediate
