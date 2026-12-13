"""统一命令行入口：串联 PDF 质量分析、样本提取、清洗、分块、建库、报告与 dry-run 抽取。"""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from .chunker import build_chunks
from .cleaner import clean_pages
from .config import KBConfig
from .database import KnowledgeDatabase
from .extractor import extract_pages
from .llm_extractor import LLMKnowledgeExtractor
from .pdf_analyzer import analyze_pdf, render_analysis_markdown
from .report_builder import generate_sample_reports, seed_local_demo_items_for_review


# 精心挑选的 20 页代表性文本样本页码（覆盖目录、果蔬总论、土豆、洋葱蒜、西红柿、果胶、香菇菌类、谷物面筋与大豆）
DEFAULT_SAMPLE_20_PAGES = [6, 12, 18, 28, 35, 36, 40, 41, 48, 52, 61, 78, 95, 110, 121, 145, 178, 210, 240, 265]


def cmd_analyze(config: KBConfig) -> dict:
    config.ensure_dirs()
    primary = analyze_pdf(
        config.primary_pdf_path,
        sample_scan_dir=config.review_dir / "sample_scans",
        detect_tables=True,
    )
    secondary = None
    if config.text_pdf_path.exists():
        secondary = analyze_pdf(config.text_pdf_path, sample_scan_dir=None, detect_tables=False)

    md_text = render_analysis_markdown(primary, secondary)
    report_md = config.review_dir / "pdf_analysis_report.md"
    report_json = config.review_dir / "pdf_analysis_report.json"
    report_md.write_text(md_text, encoding="utf-8")
    report_json.write_text(json.dumps({"primary": primary, "secondary": secondary}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[analyze] 已生成报告: {report_md}")
    return primary


def cmd_run_sample(config: KBConfig, pages: list[int] | None = None) -> None:
    config.ensure_dirs()
    sample_pages = pages or DEFAULT_SAMPLE_20_PAGES
    target_pdf = config.text_pdf_path if config.text_pdf_path.exists() else config.primary_pdf_path

    raw_pages = extract_pages(target_pdf, config.raw_dir, config.book_id, pages_to_extract=sample_pages, resume=True)
    cleaned_pages = clean_pages(raw_pages, config.cleaned_dir, convert_to_simplified=True)
    chunks = build_chunks(cleaned_pages, config.chunks_dir, config.book_id)

    db = KnowledgeDatabase(config.db_path)
    sha256 = raw_pages[0]["source_sha256"] if raw_pages else ""
    db.upsert_book(
        book_id=config.book_id,
        title=config.book_title,
        file_path=str(target_pdf),
        sha256=sha256,
        total_pages=len(raw_pages),
        rights_status="unverified",
    )
    db.upsert_chunks(chunks)

    # 写入 3 条本地编辑示范记录，且以 dry-run 方式记录抽取任务与成本预估（绝不调外部 API）
    demo_items = seed_local_demo_items_for_review(db, chunks, config.book_title)
    extractor = LLMKnowledgeExtractor(config, db)
    dry_res = asyncio.run(extractor.extract_batch(chunks, job_id="phase1_sample20_dryrun", dry_run=True))

    md_path, xlsx_path = generate_sample_reports(
        config.review_dir,
        raw_pages=raw_pages,
        cleaned_pages=cleaned_pages,
        chunks=chunks,
        demo_items=demo_items,
        source_label=str(target_pdf),
    )
    print(f"[sample] 提取 {len(raw_pages)} 页 -> 清洗 {len(cleaned_pages)} 页 -> 分块 {len(chunks)} 块")
    print(f"[sample] dry-run 成本预估: ${dry_res['cost_estimate']['estimated_cost_usd']:.6f} USD")
    print(f"[sample] 报告输出: {md_path} & {xlsx_path}")
    print(f"[sample] SQLite 数据库: {config.db_path} (表: {len(db.list_tables())} 张)")


def main() -> None:
    parser = argparse.ArgumentParser(description="食品科学知识库提取与治理 CLI")
    parser.add_argument("--root", type=Path, default=None, help="knowledge-base 根目录")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("analyze", help="执行 PDF 全书质量检测并生成 pdf_analysis_report.md")
    p_sample = sub.add_parser("sample20", help="运行 20 页代表性样本全链路提取、清洗、分块、建库与报告")
    p_sample.add_argument("--pages", type=int, nargs="*", default=None, help="自定义样本页码列表")
    sub.add_parser("phase1", help="一键运行 Phase 1 全部离线流程 (analyze + sample20)")

    args = parser.parse_args()
    cfg = KBConfig.from_env(args.root)

    if args.command == "analyze":
        cmd_analyze(cfg)
    elif args.command == "sample20":
        cmd_run_sample(cfg, pages=args.pages)
    elif args.command == "phase1":
        cmd_analyze(cfg)
        cmd_run_sample(cfg)


if __name__ == "__main__":
    main()
