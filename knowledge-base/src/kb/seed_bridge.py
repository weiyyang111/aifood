r"""桥接《食物与厨艺》知识库分块与 `f:\aifood\seed_data\ingredients_seed.json` 100 种规范食材名录。"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any


DEFAULT_SEED_ING_PATH = Path(r"f:\aifood\seed_data\ingredients_seed.json")
HIGH_VALUE_TOPICS = {"淀粉", "酵素", "毒素", "储存", "低温", "褐变", "蛋白质", "果胶", "风味"}


def build_ingredient_book_index(
    chunks: list[dict[str, Any]],
    pages_by_pdf: dict[int, dict[str, Any]],
    exports_dir: Path,
    seed_ing_path: Path | None = None,
) -> dict[str, Any]:
    """
    构建 100 种规范食材 -> 书内分块/印刷页码/原版扫描页码倒排索引，
    并生成高价值优先抽取队列 (`priority_chunk_ids`)。
    """
    exports_dir = Path(exports_dir)
    exports_dir.mkdir(parents=True, exist_ok=True)
    seed_path = seed_ing_path or DEFAULT_SEED_ING_PATH

    canonical_list: list[str] = []
    category_map: dict[str, str] = {}
    if seed_path.exists():
        for item in json.loads(seed_path.read_text(encoding="utf-8")):
            canonical_list.append(item["name"])
            category_map[item["name"]] = item["category"]
    else:
        seen = set()
        for ch in chunks:
            for ing in ch.get("ingredients", []):
                if ing not in seen:
                    seen.add(ing)
                    canonical_list.append(ing)
                    category_map[ing] = "unknown"

    index_map: dict[str, dict[str, Any]] = {
        name: {
            "category": category_map.get(name, "unknown"),
            "chunk_count": 0,
            "chunk_ids": [],
            "printed_pages": set(),
            "primary_scan_pdf_pages": set(),
            "chapters": set(),
        }
        for name in canonical_list
    }

    priority_scores: list[tuple[int, str]] = []

    for ch in chunks:
        cid = ch["chunk_id"]
        ings = ch.get("ingredients", [])
        topics = set(ch.get("topics", []))
        chap = ch.get("chapter_path", "")
        printed = ch.get("printed_pages", [])
        scan_pages = []
        for pno in ch.get("pdf_pages", []):
            pinfo = pages_by_pdf.get(int(pno))
            if pinfo and pinfo.get("primary_scan_pdf_page"):
                scan_pages.append(int(pinfo["primary_scan_pdf_page"]))

        matched_canon_cnt = 0
        for ing in ings:
            if ing in index_map:
                matched_canon_cnt += 1
                entry = index_map[ing]
                entry["chunk_count"] += 1
                entry["chunk_ids"].append(cid)
                entry["printed_pages"].update(printed)
                entry["primary_scan_pdf_pages"].update(scan_pages)
                if chap:
                    entry["chapters"].add(chap)

        # 评分排序：命中规范食材越多、涉及科学原理/食安主题越优先抽取
        score = matched_canon_cnt * 3 + len(topics & HIGH_VALUE_TOPICS) * 2
        if score > 0:
            priority_scores.append((score, cid))

    priority_scores.sort(key=lambda x: (-x[0], x[1]))

    serializable_ingredients: dict[str, Any] = {}
    covered_count = 0
    for name in canonical_list:
        entry = index_map[name]
        if entry["chunk_count"] > 0:
            covered_count += 1
        serializable_ingredients[name] = {
            "category": entry["category"],
            "chunk_count": entry["chunk_count"],
            "chunk_ids": entry["chunk_ids"],
            "printed_pages": sorted(entry["printed_pages"]),
            "primary_scan_pdf_pages": sorted(entry["primary_scan_pdf_pages"]),
            "chapters": sorted(entry["chapters"]),
        }

    # 按章节统计分块分布
    chapter_counts: dict[str, int] = defaultdict(int)
    for ch in chunks:
        chapter_counts[ch.get("chapter_path", "未知")] += 1

    payload = {
        "total_chunks_indexed": len(chunks),
        "canonical_ingredients_total": len(canonical_list),
        "covered_ingredients_count": covered_count,
        "chapter_chunk_distribution": dict(chapter_counts),
        "priority_chunk_ids": [cid for _, cid in priority_scores],
        "ingredients": serializable_ingredients,
    }

    out_path = exports_dir / "ingredient_book_index.json"
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload
