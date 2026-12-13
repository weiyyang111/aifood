"""测试 PDF 提取、跨页章节继承、印刷页回标、清洗、严格长度分块、食材归一化与桥接索引。"""

from __future__ import annotations

import json
from pathlib import Path

import pymupdf

from kb.chunker import build_chunks
from kb.cleaner import clean_pages
from kb.extractor import extract_pages
from kb.pdf_analyzer import analyze_pdf
from kb.seed_bridge import build_ingredient_book_index


def _create_sample_pdf(path: Path, pages_text: list[str]) -> Path:
    doc = pymupdf.open()
    for txt in pages_text:
        page = doc.new_page()
        page.insert_textbox(pymupdf.Rect(50, 50, 545, 780), txt, fontsize=11, fontname="china-s")
    doc.save(str(path))
    doc.close()
    return path


def test_analyze_extract_clean_chunk_and_resume(tmp_path: Path) -> None:
    pdf_path = tmp_path / "中文测试样本.pdf"
    p1 = "1\nchapter 2 | 常見蔬菜\n土豆| 083\n" + ("马铃薯块茎富含淀粉，在加热到60°C以上时发生淀粉糊化，产生绵密口感。" * 6)
    p2 = "2\n本页无章节页眉，应当自动继承上一页章节。\n" + ("番茄中的柠檬酸不会挥发，低于13°C冷藏容易让产香酵素失活。" * 6)
    p3 = "3\n" + ("青花菜和四季豆在加热时细胞壁果胶变化，切前预冷洋葱能减少硫化物刺激。" * 6)
    _create_sample_pdf(pdf_path, [p1, p2, p3])

    report = analyze_pdf(pdf_path, detect_tables=False)
    assert report["total_pages"] == 3
    assert report["text_pages_count"] == 3
    assert report["text_layer_coverage_pct"] == 100.0

    raw_dir = tmp_path / "01_raw"
    # 首次仅提取第1、2页
    first_pages = extract_pages(pdf_path, raw_dir, "TEST_BOOK", pages_to_extract=[1, 2], resume=True)
    assert [p["pdf_page"] for p in first_pages] == [1, 2]
    assert first_pages[0]["printed_page"] == 83
    assert first_pages[0]["primary_scan_pdf_page"] == 93  # printed + 10
    assert "chapter 2" in first_pages[0]["chapter_path"].lower()
    # 验证第2页跨页继承了 chapter 2
    assert first_pages[1]["chapter_path"] == first_pages[0]["chapter_path"]
    assert (raw_dir / "checkpoint_extract.json").exists()

    # 断点续传：提取全3页
    all_pages = extract_pages(pdf_path, raw_dir, "TEST_BOOK", pages_to_extract=[1, 2, 3], resume=True)
    assert [p["pdf_page"] for p in all_pages] == [1, 2, 3]
    assert all(p["source_sha256"] == report["sha256"] for p in all_pages)

    cleaned = clean_pages(all_pages, tmp_path / "02_cleaned", convert_to_simplified=True)
    assert len(cleaned) == 3
    assert "60°C" in cleaned[0]["cleaned_text"]

    chunks = build_chunks(
        cleaned,
        tmp_path / "03_chunks",
        "TEST_BOOK",
        target_min=150,
        target_max=320,
        principle_max=420,
        overlap_chars=50,
    )
    assert len(chunks) >= 2
    # 严格封顶验证（不超过 principle_max=420）
    assert all(c["char_count"] <= 420 for c in chunks)
    # 规范食材归一化验证：马铃薯->土豆、番茄->西红柿、青花菜->西兰花、四季豆->豆角
    all_ings = {ing for c in chunks for ing in c["ingredients"]}
    assert {"土豆", "西红柿", "西兰花", "豆角"}.issubset(all_ings)
    assert "马铃薯" not in all_ings and "青花菜" not in all_ings

    assert chunks[0]["previous_chunk"] is None
    assert chunks[0]["next_chunk"] == chunks[1]["chunk_id"]
    assert chunks[1]["previous_chunk"] == chunks[0]["chunk_id"]

    loaded = [
        json.loads(line)
        for line in (tmp_path / "03_chunks" / "chunks.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(loaded) == len(chunks)

    pages_by_pdf = {p["pdf_page"]: p for p in all_pages}
    bridge = build_ingredient_book_index(chunks, pages_by_pdf, tmp_path / "08_exports")
    assert bridge["covered_ingredients_count"] >= 4
    assert len(bridge["priority_chunk_ids"]) >= 1
    assert (tmp_path / "08_exports" / "ingredient_book_index.json").exists()
