"""统一命令行入口：串联 PDF 质量分析、20页样本、全书离线建库与可控分批 LLM 抽取。"""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from .aggregator import aggregate_100_ingredients
from .chunker import build_chunks
from .cleaner import clean_pages
from .cn_supplement import import_cn_supplement
from .config import KBConfig
from .database import KnowledgeDatabase
from .extractor import count_pages, extract_pages
from .llm_extractor import LLMKnowledgeExtractor
from .pdf_analyzer import analyze_pdf, render_analysis_markdown
from .report_builder import generate_fullbook_reports, generate_sample_reports, seed_local_demo_items_for_review
from .seed_bridge import build_ingredient_book_index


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


def cmd_run_sample(config: KBConfig, pages: list[int] | None = None, force: bool = False) -> None:
    config.ensure_dirs()
    sample_pages = pages or DEFAULT_SAMPLE_20_PAGES
    target_pdf = config.text_pdf_path if config.text_pdf_path.exists() else config.primary_pdf_path

    # 防止 20 页样本覆盖全书产物：全书分块已存在时默认跳过（可用 --force 强制重跑示例）
    chunks_path = config.chunks_dir / "chunks.jsonl"
    if not force and chunks_path.exists():
        try:
            existing_lines = sum(1 for ln in chunks_path.read_text(encoding="utf-8").splitlines() if ln.strip())
        except OSError:
            existing_lines = 0
        if existing_lines > 120:
            print(
                "[sample] 检测到全书分块产物（>120 块），为避免覆盖全书数据库与分块，已跳过 sample20。"
                " 如需重新生成样本，请先将 01_raw/02_cleaned/03_chunks/05_database 备份或移走后加 --force。"
            )
            return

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
        total_pages=count_pages(target_pdf),
        rights_status="unverified",
    )
    db.upsert_chunks(chunks)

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


def cmd_fullbook(
    config: KBConfig,
    force_reextract: bool = False,
    batch_size: int = 100,
    pdf_path: Path | None = None,
    book_id: str | None = None,
    book_title: str | None = None,
    subdir: str | None = None,
) -> None:
    """对文字层全书执行完整离线提取、清洗、分块、SQLite 入库、100食材倒排索引及费用预算。"""
    config.ensure_dirs()
    target_pdf = pdf_path if pdf_path else (config.text_pdf_path if config.text_pdf_path.exists() else config.primary_pdf_path)
    bid = book_id or config.book_id
    btitle = book_title or config.book_title

    raw_dir = (config.raw_dir / subdir) if subdir else config.raw_dir
    cleaned_dir = (config.cleaned_dir / subdir) if subdir else config.cleaned_dir
    chunks_dir = (config.chunks_dir / subdir) if subdir else config.chunks_dir

    if force_reextract:
        ckpt_file = raw_dir / "checkpoint_extract.json"
        if ckpt_file.exists():
            ckpt_file.unlink()
        pages_file = raw_dir / "pages.jsonl"
        if pages_file.exists():
            pages_file.unlink()

    raw_pages = extract_pages(target_pdf, raw_dir, bid, pages_to_extract=None, resume=not force_reextract)
    cleaned_pages = clean_pages(raw_pages, cleaned_dir, convert_to_simplified=True)
    chunks = build_chunks(cleaned_pages, chunks_dir, bid)

    db = KnowledgeDatabase(config.db_path)
    sha256 = raw_pages[0]["source_sha256"] if raw_pages else ""
    db.upsert_book(
        book_id=bid,
        title=btitle,
        file_path=str(target_pdf),
        sha256=sha256,
        total_pages=len(raw_pages),
        rights_status="unverified",
    )
    db.upsert_chunks(chunks)

    pages_by_pdf = {int(p["pdf_page"]): p for p in raw_pages}
    export_dir = (config.exports_dir / subdir) if subdir else config.exports_dir
    bridge_index = build_ingredient_book_index(chunks, pages_by_pdf, export_dir)

    extractor = LLMKnowledgeExtractor(config, db)
    dry_res = asyncio.run(extractor.extract_batch(chunks, job_id=f"{bid}_dryrun_plan", dry_run=True))

    report_dir = (config.review_dir / subdir) if subdir else config.review_dir
    md_path, xlsx_path = generate_fullbook_reports(
        report_dir,
        raw_pages=raw_pages,
        cleaned_pages=cleaned_pages,
        chunks=chunks,
        bridge_index=bridge_index,
        cost_estimate=dry_res["cost_estimate"],
        batch_size=batch_size,
        source_label=str(target_pdf),
    )
    max_len = max((c["char_count"] for c in chunks), default=0)
    print(f"[fullbook:{bid}] 全书 {len(raw_pages)} 页 -> 分块 {len(chunks)} 块 (最大字数={max_len})", flush=True)
    print(
        f"[fullbook:{bid}] 100食材命中 {bridge_index['covered_ingredients_count']}/{bridge_index['canonical_ingredients_total']} 种 | "
        f"优先队列 {len(bridge_index['priority_chunk_ids'])} 块",
        flush=True,
    )
    print(f"[fullbook:{bid}] 全书 LLM 预估成本: ${dry_res['cost_estimate']['estimated_cost_usd']:.4f} USD", flush=True)
    print(f"[fullbook:{bid}] 报告输出: {md_path} & {xlsx_path}", flush=True)


def cmd_extract_llm(
    config: KBConfig,
    batch_size: int = 50,
    offset: int = 0,
    limit: int | None = None,
    priority_only: bool = False,
    live: bool = False,
    job_id: str = "fullbook_live_v1",
    chunks_file: Path | None = None,
    book_title: str | None = None,
) -> None:
    """可控分批 LLM 抽取命令（默认 dry-run，开启 --live 时强校验环境变量与预算上限）。"""
    if book_title:
        config.book_title = book_title
    chunks_path = chunks_file if chunks_file else (config.chunks_dir / "chunks.jsonl")
    if not chunks_path.exists():
        raise FileNotFoundError(f"请先运行 fullbook 生成 {chunks_path}")

    all_chunks = [json.loads(ln) for ln in chunks_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    chunk_by_id = {c["chunk_id"]: c for c in all_chunks}

    if priority_only:
        idx_path = config.exports_dir / "ingredient_book_index.json"
        if not idx_path.exists():
            raise FileNotFoundError(f"请先运行 fullbook 生成 {idx_path}")
        priority_ids = json.loads(idx_path.read_text(encoding="utf-8")).get("priority_chunk_ids", [])
        target_chunks = [chunk_by_id[cid] for cid in priority_ids if cid in chunk_by_id]
    else:
        target_chunks = all_chunks

    sliced = target_chunks[offset : (offset + limit) if limit is not None else None]
    db = KnowledgeDatabase(config.db_path)
    extractor = LLMKnowledgeExtractor(config, db)

    if live:
        if not config.llm_enabled or not config.llm_api_key:
            raise RuntimeError("拒绝执行 --live：请在 .env 中设置 LLM_ENABLED=true 与有效的 LLM_API_KEY。")
        est = extractor.estimate_batch_cost(sliced)
        if not est.within_budget:
            raise RuntimeError(
                f"拒绝执行 --live：本批预估费用 ${est.estimated_cost_usd:.4f} 超出每日预算上限 ${config.llm_daily_budget_usd:.4f}。"
            )

    total_saved = 0
    total_cost = 0.0
    for start in range(0, len(sliced), batch_size):
        batch = sliced[start : start + batch_size]
        res = asyncio.run(extractor.extract_batch(batch, job_id=job_id, dry_run=(not live), resume=True))
        if not live:
            est = res["cost_estimate"]
            print(
                f"[extract-llm dry-run] 批次 {start // batch_size + 1}: {len(batch)} 块 | "
                f"预估输入 {est['estimated_input_tokens']} tokens | 费用 ${est['estimated_cost_usd']:.4f} USD",
                flush=True,
            )
        else:
            total_saved += res["items_saved"]
            total_cost += res["total_cost_usd"]
            print(
                f"[extract-llm live] 批次 {start // batch_size + 1}: 处理={res['processed']}, "
                f"跳过={res['skipped_resume']}, 入库={res['items_saved']}, 失败={res['failed']}, 花费=${res['total_cost_usd']:.4f}",
                flush=True,
            )
    if live:
        print(f"[extract-llm live] 完成：累计新增入库 {total_saved} 条，总费用 ${total_cost:.4f} USD", flush=True)


def cmd_export_structured(config: KBConfig, job_id: str = "fullbook_deepseek_v1", all_jobs: bool = False) -> None:
    """从 SQLite knowledge_items 导出 8 大分类 JSONL 至 04_structured/ 并生成实测抽取汇总报告与 Excel。"""
    from collections import Counter
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    config.ensure_dirs()
    db = KnowledgeDatabase(config.db_path)

    type_file_map = {
        "ingredient": "ingredients.jsonl",
        "flavor": "flavors.jsonl",
        "pairing": "pairings.jsonl",
        "cooking": "cooking.jsonl",
        "processing": "processing.jsonl",
        "storage": "storage.jsonl",
        "problem": "problems.jsonl",
        "principle": "principles.jsonl",
    }

    with db.connect() as conn:
        all_items = [dict(r) for r in conn.execute("SELECT * FROM knowledge_items ORDER BY id ASC").fetchall()]
        if all_jobs:
            jobs = [dict(r) for r in conn.execute("SELECT * FROM extraction_jobs WHERE status IN ('success','failed')").fetchall()]
        else:
            jobs = [dict(r) for r in conn.execute("SELECT * FROM extraction_jobs WHERE job_id = ?", (job_id,)).fetchall()]

    # 排除 Phase 1 本地编辑示范条目的纯 LLM 统计（同时导出全部非示范条目至 04_structured）
    llm_items = [it for it in all_items if it.get("evidence_type") != "editorial_example"]
    by_type: dict[str, list[dict]] = {k: [] for k in type_file_map}
    for it in llm_items:
        t = it["type"]
        if t in by_type:
            by_type[t].append(it)

    for t, fname in type_file_map.items():
        out_p = config.structured_dir / fname
        with open(out_p, "w", encoding="utf-8") as f:
            for row in by_type[t]:
                obj = {
                    "item_uid": row["item_uid"],
                    "type": row["type"],
                    "title": row["title"],
                    "ingredients": json.loads(row["ingredients_json"] or "[]"),
                    "aliases": json.loads(row["aliases_json"] or "[]"),
                    "knowledge": row["knowledge"],
                    "scientific_mechanism": row["scientific_mechanism"],
                    "operation_steps": json.loads(row["operation_steps_json"] or "[]"),
                    "conditions": json.loads(row["conditions_json"] or "[]"),
                    "exceptions": json.loads(row["exceptions_json"] or "[]"),
                    "temperature": row["temperature"],
                    "duration": row["duration"],
                    "related_ingredients": json.loads(row["related_ingredients_json"] or "[]"),
                    "related_principles": json.loads(row["related_principles_json"] or "[]"),
                    "user_questions": json.loads(row["user_questions_json"] or "[]"),
                    "keywords": json.loads(row["keywords_json"] or "[]"),
                    "source_book": row["source_book"],
                    "source_page": row["source_page"],
                    "source_chunk_id": row["source_chunk_id"],
                    "evidence_text": row["evidence_text"],
                    "evidence_type": row["evidence_type"],
                    "risk_level": row["risk_level"],
                    "rights_status": row["rights_status"],
                    "review_status": row["review_status"],
                    "commercial_publish": bool(row["commercial_publish"]),
                }
                f.write(json.dumps(obj, ensure_ascii=False) + "\n")

    job_status_cnt = Counter(j["status"] for j in jobs)
    total_ptok = sum(int(j["prompt_tokens"]) for j in jobs)
    total_ctok = sum(int(j["completion_tokens"]) for j in jobs)
    total_cost = round(sum(float(j["estimated_cost_usd"]) for j in jobs), 6)
    high_risk_cnt = sum(1 for it in llm_items if it["risk_level"] == "high_risk")
    comm_open_cnt = sum(1 for it in all_items if int(it["commercial_publish"]) == 1)
    by_book_cnt = Counter(it["source_book"] for it in llm_items)

    label_id = "all_3volumes" if all_jobs else job_id
    md_lines = [
        f"# 《食物与厨艺》全套结构化抽取总结报告 (`{label_id}`)\n",
        f"- **统计范围**：`{'全部三卷合并' if all_jobs else job_id}`",
        f"- **处理分块统计**：总记录 `{len(jobs)}` 块 | 成功 `{job_status_cnt.get('success', 0)}` | 失败 `{job_status_cnt.get('failed', 0)}`",
        f"- **实际 Token 消耗**：输入 `{total_ptok:,}` tokens | 输出 `{total_ctok:,}` tokens | 实测估算成本 **`${total_cost:.4f} USD`**",
        f"- **入库有效知识条目（去重后）**：**`{len(llm_items)}`** 条（高风险/待核对证据 `high_risk`：`{high_risk_cnt}` 条 | 商业发布已开启：`{comm_open_cnt}` 条）\n",
        "## 一、分卷知识条目分布\n",
        "| 来源书卷 (`source_book`) | 知识条目数 |",
        "|---|---:|",
    ]
    for bname, bcnt in by_book_cnt.items():
        md_lines.append(f"| {bname} | {bcnt} |")

    md_lines.extend([
        "\n## 二、8 大类知识分布与导出文件 (`04_structured/`)\n",
        "| 知识类别 (`type`) | 导出文件 | 条目数 |",
        "|---|---|---:|",
    ])
    for t, fname in type_file_map.items():
        md_lines.append(f"| `{t}` | `04_structured/{fname}` | {len(by_type[t])} |")

    failed_jobs = [j for j in jobs if j["status"] == "failed"]
    if failed_jobs:
        md_lines.append("\n## 三、失败分块清单\n")
        for fj in failed_jobs[:20]:
            md_lines.append(f"- `{fj['job_id']} / {fj['chunk_id']}`: {fj['error_message']}")

    md_name = "all_3volumes_extraction_summary.md" if all_jobs else "fullbook_extraction_summary.md"
    xlsx_name = "all_3volumes_extraction_review.xlsx" if all_jobs else "fullbook_extraction_review.xlsx"
    md_path = config.review_dir / md_name
    md_path.write_text("\n".join(md_lines), encoding="utf-8")

    wb = Workbook()
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="2F5597", end_color="2F5597", fill_type="solid")

    def style_header(ws) -> None:
        for cell in ws[1]:
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal="center", vertical="center")

    ws1 = wb.active
    ws1.title = "01_抽取汇总"
    ws1.append(["指标", "实测值"])
    ws1.append(["任务ID", job_id])
    ws1.append(["成功分块数", job_status_cnt.get("success", 0)])
    ws1.append(["失败分块数", job_status_cnt.get("failed", 0)])
    ws1.append(["输入Tokens", total_ptok])
    ws1.append(["输出Tokens", total_ctok])
    ws1.append(["实测成本(USD)", total_cost])
    ws1.append(["去重入库总数", len(llm_items)])
    ws1.append(["高风险待复核数", high_risk_cnt])
    for t, fname in type_file_map.items():
        ws1.append([f"类别:{t}", len(by_type[t])])
    style_header(ws1)
    ws1.column_dimensions["A"].width = 24
    ws1.column_dimensions["B"].width = 32

    ws2 = wb.create_sheet("02_抽取知识条目(全量)")
    ws2.append(["UID", "类型", "标题", "食材", "知识点", "科学机制", "风险等级", "证据类型", "版权状态", "审核状态", "页码", "来源Chunk", "原文证据"])
    for it in llm_items:
        ws2.append([
            it["item_uid"],
            it["type"],
            it["title"],
            ", ".join(json.loads(it["ingredients_json"] or "[]")),
            it["knowledge"],
            it["scientific_mechanism"] or "",
            it["risk_level"],
            it["evidence_type"],
            it["rights_status"],
            it["review_status"],
            it["source_page"] or "",
            it["source_chunk_id"],
            it["evidence_text"],
        ])
    style_header(ws2)
    ws2.column_dimensions["C"].width = 32
    ws2.column_dimensions["E"].width = 50
    ws2.column_dimensions["M"].width = 48

    xlsx_path = config.review_dir / xlsx_name
    wb.save(str(xlsx_path))
    print(f"[export-structured] 已导出 8 类 JSONL 共 {len(llm_items)} 条 -> {config.structured_dir}", flush=True)
    print(f"[export-structured] 报告输出: {md_path} & {xlsx_path}", flush=True)


def cmd_aggregate_100(config: KBConfig, seed_ing_path: Path | None = None) -> dict:
    """面向 100 种高频食材聚合全库知识条目，并生成高风险审核队列与工作台产物。"""
    config.ensure_dirs()
    if not config.db_path.exists():
        raise FileNotFoundError(f"未找到知识库数据库: {config.db_path}")

    res = aggregate_100_ingredients(
        config.db_path,
        config.review_dir,
        config.exports_dir,
        seed_ing_path=seed_ing_path,
    )
    grades = res["coverage_grades"]
    tiers = res["high_risk_tiers"]
    print(
        f"[aggregate-100] 扫描 {res['source_items_scanned']} 条有效知识 | "
        f"100 食材覆盖 {res['covered_ingredients_count']}/{res['canonical_ingredients_total']} 种 "
        f"(rich={grades.get('rich', 0)}, moderate={grades.get('moderate', 0)}, "
        f"sparse={grades.get('sparse', 0)}, missing={grades.get('missing', 0)})",
        flush=True,
    )
    print(
        f"[aggregate-100] 高风险队列 {res['high_risk_total']} 条: "
        f"P0_食安红线={tiers.get('P0_食安红线', 0)}, "
        f"P1_营养健康宣称核查={tiers.get('P1_营养健康宣称核查', 0)}, "
        f"P2_证据与参数待核对={tiers.get('P2_证据与参数待核对', 0)}",
        flush=True,
    )
    for key, out_p in res["outputs"].items():
        print(f"[aggregate-100] 输出 {key}: {out_p}", flush=True)
    return res


def cmd_import_cn_supplement(config: KBConfig, reaggregate: bool = True) -> dict:
    """导入 28 种中式稀疏/缺失规范食材的 168 条权威科普补充知识，并可选刷新 100 食材聚合工作台。"""
    config.ensure_dirs()
    res = import_cn_supplement(config.db_path, config.structured_dir, config.review_dir)
    print(
        f"[import-cn-supplement] 28 种中式食材 ({res['total_items_built']} 条) | "
        f"新增入库={res['inserted_count']} | 幂等跳过={res['skipped_existing_count']} | "
        f"高风险警示={res['high_risk_count']}",
        flush=True,
    )
    for key, out_p in res["outputs"].items():
        print(f"[import-cn-supplement] 输出 {key}: {out_p}", flush=True)
    if reaggregate:
        cmd_aggregate_100(config)
    return res


def main() -> None:
    parser = argparse.ArgumentParser(description="食品科学知识库提取与治理 CLI")
    parser.add_argument("--root", type=Path, default=None, help="knowledge-base 根目录")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("analyze", help="执行 PDF 全书质量检测并生成 pdf_analysis_report.md")
    p_sample = sub.add_parser("sample20", help="运行 20 页代表性样本全链路提取、清洗、分块、建库与报告")
    p_sample.add_argument("--pages", type=int, nargs="*", default=None, help="自定义样本页码列表")
    p_sample.add_argument("--force", action="store_true", help="即使已存在全书分块也强制重跑 20 页样本")
    sub.add_parser("phase1", help="一键运行 Phase 1 全部离线流程 (analyze + sample20)")

    p_full = sub.add_parser("fullbook", help="运行文字层全书离线提取、清洗、分块、建库与100食材索引")
    p_full.add_argument("--force", action="store_true", help="清除断点缓存重新提取全书")
    p_full.add_argument("--batch-size", type=int, default=100, help="预算规划每批块数")
    p_full.add_argument("--pdf", type=Path, default=None, help="指定文字层 PDF 路径")
    p_full.add_argument("--book-id", type=str, default=None)
    p_full.add_argument("--book-title", type=str, default=None)
    p_full.add_argument("--subdir", type=str, default=None, help="按卷隔离子目录名")

    p_llm = sub.add_parser("extract-llm", help="分批结构化抽取（默认 dry-run，加 --live 才调 API）")
    p_llm.add_argument("--batch-size", type=int, default=50)
    p_llm.add_argument("--offset", type=int, default=0)
    p_llm.add_argument("--limit", type=int, default=None)
    p_llm.add_argument("--priority-only", action="store_true")
    p_llm.add_argument("--live", action="store_true")
    p_llm.add_argument("--job-id", type=str, default="fullbook_live_v1")
    p_llm.add_argument("--chunks-file", type=Path, default=None)
    p_llm.add_argument("--book-title", type=str, default=None)

    p_exp = sub.add_parser("export-structured", help="导出 8 类结构化 JSONL 与实测汇总报告")
    p_exp.add_argument("--job-id", type=str, default="fullbook_deepseek_v1")
    p_exp.add_argument("--all-jobs", action="store_true")

    p_agg = sub.add_parser("aggregate-100", help="面向 100 高频食材聚合知识并生成人工审核工作台")
    p_agg.add_argument("--seed-ingredients", type=Path, default=None, help="规范食材 JSON 路径")

    p_sup = sub.add_parser("import-cn-supplement", help="导入 28 种中式食材权威国标/科普补充条目并重算聚合")
    p_sup.add_argument("--no-reaggregate", action="store_true", help="仅入库与导出 JSONL，不自动重算 aggregate-100")

    args = parser.parse_args()
    cfg = KBConfig.from_env(args.root)

    if args.command == "analyze":
        cmd_analyze(cfg)
    elif args.command == "sample20":
        cmd_run_sample(cfg, pages=args.pages, force=args.force)
    elif args.command == "phase1":
        cmd_analyze(cfg)
        cmd_run_sample(cfg)
    elif args.command == "fullbook":
        cmd_fullbook(
            cfg,
            force_reextract=args.force,
            batch_size=args.batch_size,
            pdf_path=args.pdf,
            book_id=args.book_id,
            book_title=args.book_title,
            subdir=args.subdir,
        )
    elif args.command == "extract-llm":
        cmd_extract_llm(
            cfg,
            batch_size=args.batch_size,
            offset=args.offset,
            limit=args.limit,
            priority_only=args.priority_only,
            live=args.live,
            job_id=args.job_id,
            chunks_file=args.chunks_file,
            book_title=args.book_title,
        )
    elif args.command == "export-structured":
        cmd_export_structured(cfg, job_id=args.job_id, all_jobs=args.all_jobs)
    elif args.command == "aggregate-100":
        cmd_aggregate_100(cfg, seed_ing_path=args.seed_ingredients)
    elif args.command == "import-cn-supplement":
        cmd_import_cn_supplement(cfg, reaggregate=not args.no_reaggregate)


if __name__ == "__main__":
    main()
