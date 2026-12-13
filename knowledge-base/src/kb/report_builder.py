"""20 页代表性样本 Markdown 与 Excel 人工检查报告生成器 + 本地示范结构化待审样本。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from .database import KnowledgeDatabase
from .schemas import EvidenceType, KnowledgeItemSchema, KnowledgeType, ReviewStatus, RightsStatus, RiskLevel


def seed_local_demo_items_for_review(
    db: KnowledgeDatabase,
    chunks: list[dict[str, Any]],
    book_title: str,
) -> list[dict[str, Any]]:
    """
    Phase 1 严禁调用外部大模型，因此仅从本地已提取出的 20 页样本分块中，
    以「人工编辑示范 (`editorial_example`)」身份写入 3 条待审记录用于演示 Streamlit 左右对照审核台，
    所有版权字段均严格标为 unverified / pending / commercial_publish=False。
    """
    if not chunks:
        return []

    def find_chunk(keyword: str, fallback_idx: int = 0) -> dict[str, Any]:
        for c in chunks:
            if keyword in c.get("content", ""):
                return c
        return chunks[min(fallback_idx, len(chunks) - 1)]

    c_potato = find_chunk("土豆", 0)
    c_tomato = find_chunk("番茄", min(1, len(chunks) - 1))
    c_onion = find_chunk("洋葱", min(2, len(chunks) - 1))

    def snippet(ch: dict[str, Any], kw: str) -> str:
        txt = ch["content"]
        pos = txt.find(kw)
        if pos >= 0:
            start = max(0, pos - 20)
            return txt[start : start + 140].strip()
        return txt[:140].strip()

    demo_schemas = [
        KnowledgeItemSchema(
            type=KnowledgeType.STORAGE,
            title="土豆储存温度区间与低温变甜机制（Phase1 审核示范）",
            ingredients=["土豆"],
            aliases=["马铃薯", "洋芋"],
            knowledge="土豆理想储藏温度为7~10°C避光环境；温度过高易发芽，温度过低会促使部分淀粉分解为糖类。",
            scientific_mechanism="低温下块茎新陈代谢改变，淀粉转化为还原糖。",
            operation_steps=["置于7~10°C避光阴凉通风处保存", "避免直接放进普通冰箱低温冷藏室"],
            conditions=["成熟秋季采收土豆长期储存"],
            exceptions=["已切开或煮熟后的土豆不可久置"],
            temperature="7~10°C",
            duration="数月",
            related_ingredients=[],
            related_principles=["淀粉分解"],
            user_questions=["土豆为什么不能放冰箱冷藏？"],
            keywords=["土豆", "储存温度", "淀粉转糖"],
            source_book=book_title,
            source_page=(c_potato.get("printed_pages") or c_potato.get("pdf_pages") or [None])[0],
            source_chunk_id=c_potato["chunk_id"],
            evidence_text=snippet(c_potato, "7~10°C" if "7~10°C" in c_potato["content"] else "土豆"),
            evidence_type=EvidenceType.EDITORIAL_EXAMPLE,
            risk_level=RiskLevel.NORMAL,
            rights_status=RightsStatus.UNVERIFIED,
            review_status=ReviewStatus.PENDING,
            commercial_publish=False,
        ),
        KnowledgeItemSchema(
            type=KnowledgeType.STORAGE,
            title="番茄受冷害温度阈值与风味恢复条件（Phase1 审核示范）",
            ingredients=["西红柿"],
            aliases=["番茄"],
            knowledge="番茄原产温带，低于13°C易受冻伤并使产香酵素失活，导致香气流失与果肉粉质化。",
            scientific_mechanism="低温损伤细胞膜并抑制产生风味的酵素活性。",
            operation_steps=["室温阴凉处存放未熟或熟透番茄", "若曾冷藏，食用前可在室温回温数天部分恢复风味"],
            conditions=["完整生鲜番茄储藏"],
            exceptions=["切开后剩余番茄仍需短时冷藏防变质"],
            temperature="高于13°C（室温）",
            duration=None,
            related_ingredients=[],
            related_principles=["低温冷害"],
            user_questions=["西红柿放冰箱为什么没味道了？"],
            keywords=["番茄", "冷藏", "风味流失"],
            source_book=book_title,
            source_page=(c_tomato.get("printed_pages") or c_tomato.get("pdf_pages") or [None])[0],
            source_chunk_id=c_tomato["chunk_id"],
            evidence_text=snippet(c_tomato, "13°C" if "13°C" in c_tomato["content"] else "番茄"),
            evidence_type=EvidenceType.EDITORIAL_EXAMPLE,
            risk_level=RiskLevel.NORMAL,
            rights_status=RightsStatus.UNVERIFIED,
            review_status=ReviewStatus.PENDING,
            commercial_publish=False,
        ),
        KnowledgeItemSchema(
            type=KnowledgeType.PROCESSING,
            title="土豆发芽变绿龙葵素高风险提示（Phase1 审核示范）",
            ingredients=["土豆"],
            aliases=["马铃薯"],
            knowledge="光照与逆境会促使土豆形成叶绿素变绿并伴随有毒生物碱茄碱与卡茄碱倍增，严重时可致消化与神经系统毒性。",
            scientific_mechanism="光线诱导表皮同时合成叶绿素与糖苷生物碱，后者具有苦味与细胞毒性。",
            operation_steps=["避光保存防止变绿", "若发绿轻微须厚削去皮，发苦或严重发绿整颗丢弃"],
            conditions=["发现表皮变绿、发芽或明显苦味时"],
            exceptions=[],
            temperature=None,
            duration=None,
            related_ingredients=[],
            related_principles=["生物碱积累"],
            user_questions=["发绿的土豆削皮还能吃吗？"],
            keywords=["土豆", "茄碱", "龙葵素", "食品安全"],
            source_book=book_title,
            source_page=(c_onion.get("printed_pages") or c_potato.get("pdf_pages") or [None])[0],
            source_chunk_id=c_potato["chunk_id"],
            evidence_text=snippet(c_potato, "茄碱" if "茄碱" in c_potato["content"] else "土豆"),
            evidence_type=EvidenceType.EDITORIAL_EXAMPLE,
            risk_level=RiskLevel.HIGH_RISK,
            rights_status=RightsStatus.UNVERIFIED,
            review_status=ReviewStatus.PENDING,
            commercial_publish=False,
        ),
    ]

    inserted: list[dict[str, Any]] = []
    for item in demo_schemas:
        db.insert_knowledge_item(item)
        inserted.append(item.model_dump(mode="json"))
    return inserted


def generate_sample_reports(
    review_dir: Path,
    raw_pages: list[dict[str, Any]],
    cleaned_pages: list[dict[str, Any]],
    chunks: list[dict[str, Any]],
    demo_items: list[dict[str, Any]],
    source_label: str,
) -> tuple[Path, Path]:
    """生成可供人工检查的 sample_20pages_report.md 和 sample_20pages_report.xlsx。"""
    review_dir = Path(review_dir)
    review_dir.mkdir(parents=True, exist_ok=True)

    md_path = review_dir / "sample_20pages_report.md"
    xlsx_path = review_dir / "sample_20pages_report.xlsx"

    cleaned_by_page = {p["pdf_page"]: p for p in cleaned_pages}

    # 1. Markdown 报告
    md_lines = [
        "# 20 页代表性样本处理报告 (`sample_20pages_report.md`)\n",
        f"- **文本提取来源**：`{source_label}`",
        f"- **提取样本页数**：{len(raw_pages)} 页",
        f"- **生成语义分块**：{len(chunks)} 块",
        f"- **待审示范结构化条目**：{len(demo_items)} 条（`editorial_example`，未调用外部付费 LLM API）\n",
        "## 一、逐页提取与清洗质量检查\n",
        "| PDF页 | 印刷页 | 章节路径 | 原始字符 | 清洗后字符 | 表格 | 图注 | 跨页合并 | 质量标记 (`quality_flags`) |",
        "|---:|---:|---|---:|---:|---:|---:|:---:|---|",
    ]

    for rp in raw_pages:
        pno = rp["pdf_page"]
        cp = cleaned_by_page.get(pno, {})
        flags = ", ".join(cp.get("quality_flags", [])) or "clean"
        merged = "是" if cp.get("merged_from_next_page") else "否"
        md_lines.append(
            f"| {pno} | {rp.get('printed_page') or '-'} | {rp.get('chapter_path','')} | "
            f"{rp.get('char_count',0)} | {len(cp.get('cleaned_text',''))} | "
            f"{len(rp.get('tables',[]))} | {len(rp.get('captions',[]))} | {merged} | `{flags}` |"
        )

    md_lines.append("\n## 二、语义分块质量概览\n")
    md_lines.append("| Chunk ID | PDF 页码 | 字数 | 识别食材 | 识别主题 | 首尾链指针 |")
    md_lines.append("|---|---|---:|---|---|---|")
    for ch in chunks[:25]:
        md_lines.append(
            f"| `{ch['chunk_id']}` | {ch['pdf_pages']} | {ch['char_count']} | "
            f"{'、'.join(ch['ingredients'][:4]) or '-'} | {'、'.join(ch['topics'][:4]) or '-'} | "
            f"`{ch['previous_chunk'] or 'HEAD'}` → `{ch['next_chunk'] or 'TAIL'}` |"
        )

    md_path.write_text("\n".join(md_lines), encoding="utf-8")

    # 2. Excel 多 Sheet 人工核验报表
    wb = Workbook()
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="2F5597", end_color="2F5597", fill_type="solid")

    def style_header(ws) -> None:
        for cell in ws[1]:
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal="center", vertical="center")

    # Sheet 1: 概览
    ws1 = wb.active
    ws1.title = "01_处理概览"
    ws1.append(["指标", "数值", "说明"])
    ws1.append(["样本来源", source_label, "仅用于 Phase 1 离线示范，未向外部上传"])
    ws1.append(["处理页数", len(raw_pages), "覆盖目录、蔬菜、果实、谷物、香料与原理"])
    ws1.append(["生成语义块总数", len(chunks), "300~800字（科学原理放宽至1200字）"])
    ws1.append(["待审示例知识数", len(demo_items), "已打上 unverified / pending / commercial_publish=False"])
    style_header(ws1)
    ws1.column_dimensions["A"].width = 24
    ws1.column_dimensions["B"].width = 48
    ws1.column_dimensions["C"].width = 48

    # Sheet 2: 逐页对比
    ws2 = wb.create_sheet("02_逐页提取与清洗")
    ws2.append(["PDF页", "印刷页", "章节", "原始字数", "清洗后字数", "质量标记", "清洗后文本预览(前300字)"])
    for rp in raw_pages:
        pno = rp["pdf_page"]
        cp = cleaned_by_page.get(pno, {})
        ws2.append([
            pno,
            rp.get("printed_page") or "",
            cp.get("chapter_path", ""),
            rp.get("char_count", 0),
            len(cp.get("cleaned_text", "")),
            ", ".join(cp.get("quality_flags", [])) or "clean",
            cp.get("cleaned_text", "")[:300],
        ])
    style_header(ws2)
    ws2.column_dimensions["C"].width = 24
    ws2.column_dimensions["F"].width = 28
    ws2.column_dimensions["G"].width = 70

    # Sheet 3: 语义分块
    ws3 = wb.create_sheet("03_语义分块清单")
    ws3.append(["Chunk ID", "PDF页码", "字数", "食材元数据", "主题元数据", "质量标记", "前块", "后块", "分块正文"])
    for ch in chunks:
        ws3.append([
            ch["chunk_id"],
            str(ch["pdf_pages"]),
            ch["char_count"],
            ", ".join(ch["ingredients"]),
            ", ".join(ch["topics"]),
            ", ".join(ch["quality_flags"]),
            ch["previous_chunk"] or "",
            ch["next_chunk"] or "",
            ch["content"],
        ])
    style_header(ws3)
    ws3.column_dimensions["A"].width = 20
    ws3.column_dimensions["I"].width = 80

    # Sheet 4: 示范知识条目
    ws4 = wb.create_sheet("04_审核示范条目")
    ws4.append(["类型", "标题", "食材", "知识点", "风险等级", "版权状态", "审核状态", "商业发布", "来源Chunk", "原文证据"])
    for it in demo_items:
        ws4.append([
            it["type"],
            it["title"],
            ", ".join(it["ingredients"]),
            it["knowledge"],
            it["risk_level"],
            it["rights_status"],
            it["review_status"],
            str(it["commercial_publish"]),
            it["source_chunk_id"],
            it["evidence_text"],
        ])
    style_header(ws4)
    ws4.column_dimensions["B"].width = 36
    ws4.column_dimensions["D"].width = 50
    ws4.column_dimensions["J"].width = 50

    wb.save(str(xlsx_path))
    return md_path, xlsx_path


def generate_fullbook_reports(
    review_dir: Path,
    raw_pages: list[dict[str, Any]],
    cleaned_pages: list[dict[str, Any]],
    chunks: list[dict[str, Any]],
    bridge_index: dict[str, Any],
    cost_estimate: dict[str, Any],
    batch_size: int = 100,
    source_label: str = "",
) -> tuple[Path, Path]:
    """生成全书离线预处理与 Phase 2 预算规划报告（Markdown + 多 Sheet Excel）。"""
    review_dir = Path(review_dir)
    review_dir.mkdir(parents=True, exist_ok=True)
    md_path = review_dir / "fullbook_preparation_report.md"
    xlsx_path = review_dir / "fullbook_chunks_overview.xlsx"

    char_counts = [int(c["char_count"]) for c in chunks]
    max_len = max(char_counts) if char_counts else 0
    min_len = min(char_counts) if char_counts else 0
    avg_len = round(sum(char_counts) / len(char_counts), 1) if char_counts else 0.0
    over_1200 = sum(1 for x in char_counts if x > 1200)

    header_matched_pages = sum(1 for p in raw_pages if p.get("printed_page_source") == "header_marker")
    scan_linked_pages = sum(1 for p in raw_pages if p.get("primary_scan_pdf_page") is not None)

    ing_rows = [
        (name, info["category"], info["chunk_count"], info["printed_pages"][:8])
        for name, info in bridge_index["ingredients"].items()
        if info["chunk_count"] > 0
    ]
    ing_rows.sort(key=lambda x: (-x[2], x[0]))

    total_batches = (len(chunks) + batch_size - 1) // batch_size if chunks else 0
    priority_cnt = len(bridge_index.get("priority_chunk_ids", []))

    md_lines = [
        "# 《食物与厨艺：蔬果、香料、谷物》全书离线入库与抽取准备报告\n",
        f"- **文本处理源**：`{source_label}`",
        f"- **全书页数**：{len(raw_pages)} 页（真实纸书印刷页眉回标：{header_matched_pages} 页 | 关联原版扫描页：{scan_linked_pages} 页）",
        f"- **清洗后分块总数**：{len(chunks)} 块",
        f"- **分块字数统计**：最小 `{min_len}` / 平均 `{avg_len}` / 最大 `{max_len}` 字（>1200字越界块：`{over_1200}` 块）",
        f"- **100 种规范食材覆盖**：命中 `{bridge_index['covered_ingredients_count']} / {bridge_index['canonical_ingredients_total']}` 种",
        f"- **高价值优先队列 (`priority_chunk_ids`)**：`{priority_cnt}` 块（命中高频食材/核心原理，建议 Phase 2 优先抽取）\n",
        "## 一、章节分布与全书结构\n",
        "| 章节路径 | 语义分块数 |",
        "|---|---:|",
    ]
    for chap, cnt in bridge_index.get("chapter_chunk_distribution", {}).items():
        md_lines.append(f"| {chap} | {cnt} |")

    md_lines.extend(
        [
            "\n## 二、100 种规范食材覆盖 Top 25\n",
            "| 规范食材 | 分类 | 命中分块数 | 涉及纸书印刷页码示例 |",
            "|---|---|---:|---|",
        ]
    )
    for name, cat, cnt, pages in ing_rows[:25]:
        md_lines.append(f"| {name} | `{cat}` | {cnt} | {pages} |")

    md_lines.extend(
        [
            "\n## 三、Phase 2 分批 LLM 抽取与成本预估（`dry-run` 离线测算）\n",
            f"- **全书预估输入 Tokens**：`{cost_estimate['estimated_input_tokens']:,}`",
            f"- **全书预估输出 Tokens**：`{cost_estimate['estimated_output_tokens']:,}`",
            f"- **全书预估总费用**：`${cost_estimate['estimated_cost_usd']:.4f} USD`（按单批 `{batch_size}` 块共建议分 `{total_batches}` 批执行，全程支持断点续传）\n",
            "```powershell",
            "# 1. 先以默认 dry-run 验证批次队列：",
            "powershell -ExecutionPolicy Bypass -File f:\\aifood\\knowledge-base\\scripts\\run_fullbook_extract.ps1",
            "",
            "# 2. 配置好 .env 的 LLM_API_KEY 且确认预算后，优先抽取高价值前 50 块：",
            "powershell -ExecutionPolicy Bypass -File f:\\aifood\\knowledge-base\\scripts\\run_fullbook_extract.ps1 -Live -PriorityOnly -BatchSize 50 -Limit 50",
            "```",
        ]
    )
    md_path.write_text("\n".join(md_lines), encoding="utf-8")

    # 多 Sheet Excel 总览
    wb = Workbook()
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="2F5597", end_color="2F5597", fill_type="solid")

    def style_header(ws) -> None:
        for cell in ws[1]:
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal="center", vertical="center")

    ws1 = wb.active
    ws1.title = "01_全书质量与预算"
    ws1.append(["项目", "统计值", "备注"])
    ws1.append(["提取页数", len(raw_pages), "全部基于干净 EPUB 文字层"])
    ws1.append(["印刷页眉精确回标页数", header_matched_pages, "已映射至原版扫描 PDF 页码 (printed + 10)"])
    ws1.append(["分块总数", len(chunks), f"最大字数={max_len} (越界={over_1200})"])
    ws1.append(["规范食材命中数", f"{bridge_index['covered_ingredients_count']}/{bridge_index['canonical_ingredients_total']}", "已归一映射别名"])
    ws1.append(["优先抽取队列", priority_cnt, "命中高频食材或科学主题"])
    ws1.append(["全书LLM预估费用(USD)", cost_estimate["estimated_cost_usd"], f"建议分{total_batches}批执行"])
    style_header(ws1)
    ws1.column_dimensions["A"].width = 26
    ws1.column_dimensions["B"].width = 24
    ws1.column_dimensions["C"].width = 48

    ws2 = wb.create_sheet("02_100食材书内索引")
    ws2.append(["规范食材", "分类", "命中分块数", "涉及印刷页码", "对应原版扫描PDF页", "章节列表"])
    for name, info in bridge_index["ingredients"].items():
        ws2.append([
            name,
            info["category"],
            info["chunk_count"],
            str(info["printed_pages"][:20]),
            str(info["primary_scan_pdf_pages"][:20]),
            " | ".join(info["chapters"][:5]),
        ])
    style_header(ws2)
    ws2.column_dimensions["A"].width = 16
    ws2.column_dimensions["D"].width = 32
    ws2.column_dimensions["E"].width = 32
    ws2.column_dimensions["F"].width = 48

    ws3 = wb.create_sheet("03_全书语义分块清单")
    ws3.append(["Chunk ID", "章节路径", "EPUB页", "印刷页", "字数", "规范食材", "主题", "内容预览(前180字)"])
    for ch in chunks:
        ws3.append([
            ch["chunk_id"],
            ch["chapter_path"],
            str(ch["pdf_pages"]),
            str(ch["printed_pages"]),
            ch["char_count"],
            ", ".join(ch["ingredients"]),
            ", ".join(ch["topics"]),
            ch["content"][:180],
        ])
    style_header(ws3)
    ws3.column_dimensions["A"].width = 20
    ws3.column_dimensions["B"].width = 36
    ws3.column_dimensions["F"].width = 30
    ws3.column_dimensions["H"].width = 64

    wb.save(str(xlsx_path))
    return md_path, xlsx_path

