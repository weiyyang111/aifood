# 食品科学知识库提取与治理系统（`knowledge-base`）

面向「食知方」微信小程序的独立知识工程子系统：把《食物与厨艺：蔬果、香料、谷物》从 PDF
转化为**可追溯、可审核、可发布**的结构化食品科学知识库。系统与小程序/后端完全解耦，
仅在 `F:\aifood\knowledge-base` 内读写，不修改原始 PDF，也不改动现有微信小程序功能。

> 依据文档：`../知识库建设.md` 第九章（第一阶段开发指令）、第十章（商业版权治理规范）。

---

## 一、Phase 1 实测结论（先看这里）

| 检查项 | 实测结果 |
|---|---|
| 原始 PDF | `食物与厨艺-蔬果香料谷物-可搜索版-原版可搜索.pdf`，371 页，118.83 MB |
| 文字层覆盖率 | **0.0%（371 页全部为整页扫描图像）** —— 文件名虽含“可搜索版”，但实际不含文字层 |
| 内置书签 | 365 条，印刷页偏移 `printed = pdf_page - 10` |
| 文本底座 | 同书高保真 EPUB 文本版 PDF（295 页，100% 文字层）—— 仅本地读取，未上传 |
| 全文分块 | **512 块**，字数 188 ~ 1195（均值 774.7），无越界块 |
| 20 页代表性样本 | 20 页 → 34 块，覆盖正文/图注/表格标记/复杂版面，报告见 `07_review/sample_20pages_report.md` |
| 结构化抽取 | **3344 条**（8 类，人工待审）：高风险 333 条；证据无法在原文块定位 2 条（均为表格内容，已降级 `derived`） |
| 抽取成本 | DeepSeek `deepseek-chat`：输入 577,653 / 输出 1,271,108 tokens，**$0.6956 USD** |
| 自动化测试 | 6 项全部通过（`pytest tests`） |
| 审核台 | Streamlit 左右对照审核台，已验证可加载 3348 条待审数据 |

> [!IMPORTANT]
> **与“本阶段暂不调用付费大模型 API”的偏差说明**：Phase 1 的离线脚本
> `scripts/run_phase1.ps1` 本身不发起任何外部 API 调用；但后续另行执行了一次
> 全书 DeepSeek 结构化抽取（`fullbook_deepseek_v1`，$0.6956），用于验证抽取质量与成本。
> 该批 3348 条数据全部处于 `pending` / `unverified` / `commercial_publish=0`，
> 未进入任何对外发布链路。若不希望保留付费结果，删除 `04_structured/` 与
> `05_database/food_knowledge.db` 中对应批次后重跑离线流程即可。

---

## 二、快速开始（Windows PowerShell）

### 1. 创建独立虚拟环境

```powershell
powershell -ExecutionPolicy Bypass -File f:\aifood\knowledge-base\scripts\setup_venv.ps1
```

脚本优先使用 `uv` + Python 3.12（已验证可安装 `streamlit 1.68` / `pymupdf 2.2` / `opencc`）。
当前仓库内已存在可用的 `.venv`（Python 3.12.13，全部依赖就绪）。

### 2. 运行 Phase 1 离线全链路 + 测试

```powershell
powershell -ExecutionPolicy Bypass -File f:\aifood\knowledge-base\scripts\run_phase1.ps1
```

> 注意：若 `03_chunks/chunks.jsonl` 已存在全书分块（>120 块），`sample20` 会自动跳过，
> 以免覆盖全书数据库；需要重跑样本时使用 `python -m kb.cli sample20 --force`。

### 3. 启动人工审核台

```powershell
powershell -ExecutionPolicy Bypass -File f:\aifood\knowledge-base\scripts\run_review_ui.ps1
```

左侧显示原文 Chunk、PDF/印刷页码、`quality_flags` 与 `evidence_text`；
右侧可编辑结构化字段，并执行 **保存修改 / 通过 / 拒绝 / 重新提取**，
每次操作写入 `review_records`（含审核前快照）。

### 4. 查看实测统计

```powershell
f:\aifood\knowledge-base\.venv\Scripts\python.exe f:\aifood\knowledge-base\scripts\pipeline_stats.py
```

---

## 三、命令行一览

```powershell
$env:PYTHONPATH = "f:\aifood\knowledge-base\src"
$Py = "f:\aifood\knowledge-base\.venv\Scripts\python.exe"

& $Py -m kb.cli --root f:\aifood\knowledge-base analyze            # 全书质量检测
& $Py -m kb.cli --root f:\aifood\knowledge-base sample20          # 20 页样本全链路
& $Py -m kb.cli --root f:\aifood\knowledge-base fullbook          # 全书离线建库（不调 LLM）
& $Py -m kb.cli --root f:\aifood\knowledge-base extract-llm       # 分批抽取（默认 dry-run）
& $Py -m kb.cli --root f:\aifood\knowledge-base export-structured # 导出 8 类 JSONL + Excel
```

`extract-llm` 仅在显式加 `--live` 且 `.env` 配置了 `LLM_ENABLED=true` 与密钥时才调用 API，
并受 `LLM_DAILY_BUDGET_USD` 预算上限保护；所有调用写入 `extraction_jobs`。

---

## 四、目录与产物

```text
knowledge-base/
├─ 01_raw/            pages.jsonl（逐页原文/坐标/字体/图注/表格/SHA256）、fulltext.md、toc.json、断点
├─ 02_cleaned/        cleaned.jsonl、chapters/*.md（去页眉页脚、断行修复、跨页合并、质量标记）
├─ 03_chunks/         chunks.jsonl（严格 300~800 字，原理 ≤1200 字；前后链指针；页码溯源）
├─ 04_structured/     8 类知识 JSONL（ingredient/flavor/pairing/cooking/processing/storage/problem/principle）
├─ 05_database/       food_knowledge.db（11 张表，结构与门禁见 docs/database_schema.md）
├─ 06_vector/         预留向量库目录
├─ 07_review/         PDF 质量报告、20 页样本报告(MD/XLSX)、全书抽取汇总、扫描预览图
├─ 08_exports/        ingredient_book_index.json（100 食材 × 章节/页码倒排，供 Phase 2 优先抽取）
├─ docs/              database_schema.md、phase2_next_steps.md
├─ source_text/       同书 EPUB 文本版 PDF 本地副本（git 忽略，仅本机用于高保真文本提取）
├─ prompts/           extract_knowledge.md（8 类 Schema + 强约束抽取 Prompt）
├─ review_app/        Streamlit 审核台
├─ scripts/           setup_venv / run_phase1 / run_review_ui / run_fullbook_extract /
│                     pipeline_stats / evidence_audit
├─ src/kb/            config/checkpoint/pdf_analyzer/extractor/cleaner/chunker/schemas/database/
│                     llm_extractor/report_builder/seed_bridge/cli
└─ tests/             schema/DB/治理门禁、PDF 提取清洗分块断点、LLM 重试去重证据核对
```

关键报告：
- [PDF 质量分析报告](07_review/pdf_analysis_report.md)
- [20 页样本处理报告](07_review/sample_20pages_report.md) 与 [Excel 核验表](07_review/sample_20pages_report.xlsx)
- [全书抽取汇总](07_review/fullbook_extraction_summary.md) 与 [Excel 审核表](07_review/fullbook_extraction_review.xlsx)
- [数据库结构说明](docs/database_schema.md)
- [下一阶段方案](docs/phase2_next_steps.md)

---

## 五、质量与版权治理

- **不猜测原文**：所有清洗只删除/合并/纠错，不用模型补字；无法确认的页面打 `quality_flags`
  并保留人工复核入口。
- **来源追溯**：每条知识强制携带 `source_chunk_id → 页码 → evidence_text`；
  `evidence_text` 必须能在对应 chunk 原文中定位，否则自动降级为 `derived` 并标记 `high_risk`。
- **商业发布门禁**：默认 `rights_status=unverified`、`review_status=pending`、`commercial_publish=false`；
  仅当审核通过且授权状态为 `licensed/original` 时才允许商业发布（Schema 与 DB 双层强制）。
- **密钥管理**：API 密钥只从环境变量读取（`.env` 的 `LLM_API_KEY_ENV` 指向变量名），
  `.env`、原始 PDF、提取文本、数据库、密钥均已在 `.gitignore` 中排除。

---

## 六、已知限制

1. 原始 PDF 无文字层，`printed_page` 回标依赖 EPUB 文本版页眉锚点：295 页中 135 页为
   精确页眉命中，其余为页序兜底，存在误差；Phase 2 需按 `docs/phase2_next_steps.md`
   完善映射或改用高精度 OCR。
2. EPUB 文本版为繁体版，清洗时统一转简体（OpenCC `tw2sp`），专有名词已保留。
3. 抽取 Prompt 仍会产出少量“过度概括/重复标题”条目（3344 条 / 3324 个独立标题，20 组重名），
   需在审核阶段合并。
4. 当前 11 张表未建二级索引；全量检索性能在 Phase 2 接向量库时统一优化。
