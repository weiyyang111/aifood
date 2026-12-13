"""测试 PDF 提取、清洗、语义分块与断点续传逻辑。"""

from __future__ import annotations

import json
from pathlib import Path

import pymupdf

from kb.chunker import build_chunks
from kb.cleaner import clean_pages
from kb.extractor import extract_pages
from kb.pdf_analyzer import analyze_pdf


def _create_sample_pdf(path: Path, pages_text: list[str]) -> Path:
    doc = pymupdf.open()
    for txt in pages_text:
        page = doc.new_page()
        page.insert_text((50, 72), txt, fontsize=11)
    doc.save(str(path))
    doc.close()
    return path


def test_analyze_extract_clean_chunk_and_resume(tmp_path: Path) -> None:
    pdf_path = tmp_path / "中文测试样本.pdf"
    p1 = "食物与厨艺页眉\n1\n土豆块茎富含淀粉，在加热到60°C以上时发生淀粉糊化，产生绵密口感。" * 5
    p2 = "食物与厨艺页眉\n2\n番茄中的柠檬酸和苹果酸不会挥发，低于13°C冷藏容易让产香酵素失活，风味大幅下降。" * 5
    p3 = "食物与厨艺页眉\n3\n洋葱含有硫化物，切前冷藏30分钟能减缓酶促反应，降低催泪刺激。" * 5
    _create_sample_pdf(pdf_path, [p1, p2, p3])

    report = analyze_pdf(pdf_path, detect_tables=False)
    assert report["total_pages"] == 3
    assert report["text_pages_count"] == 3
    assert report["text_layer_coverage_pct"] == 100.0

    raw_dir = tmp_path / "01_raw"
    # 首次仅提取第1、2页
    first_pages = extract_pages(pdf_path, raw_dir, "TEST_BOOK", pages_to_extract=[1, 2], resume=True)
    assert [p["pdf_page"] for p in first_pages] == [1, 2]
    assert (raw_dir / "checkpoint_extract.json").exists()

    # 断点续传：提取全3页，不应丢失已有2页
    all_pages = extract_pages(pdf_path, raw_dir, "TEST_BOOK", pages_to_extract=[1, 2, 3], resume=True)
    assert [p["pdf_page"] for p in all_pages] == [1, 2, 3]
    assert all(p["source_sha256"] == report["sha256"] for p in all_pages)

    cleaned = clean_pages(all_pages, tmp_path / "02_cleaned", convert_to_simplified=True)
    assert len(cleaned) == 3
    assert "60°C" in cleaned[0]["cleaned_text"]

    chunks = build_chunks(cleaned, tmp_path / "03_chunks", "TEST_BOOK", target_min=150, target_max=500, overlap_chars=40)
    assert len(chunks) >= 2
    assert chunks[0]["previous_chunk"] is None
    assert chunks[0]["next_chunk"] == chunks[1]["chunk_id"]
    assert chunks[1]["previous_chunk"] == chunks[0]["chunk_id"]
    assert (tmp_path / "03_chunks" / "chunks.jsonl").exists()
    loaded = [json.loads(line) for line in (tmp_path / "03_chunks" / "chunks.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(loaded) == len(chunks)
