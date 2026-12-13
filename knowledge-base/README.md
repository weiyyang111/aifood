# 食品科学知识库提取与治理系统 (`knowledge-base`)

依据《知识库建设.md》第九章（第一阶段开发指令）与第十章（商业版权治理规范）构建的独立知识工程系统，全面兼容 Windows 中文路径与 UTF-8 编码。

---

## 一、快速运行（Windows PowerShell）

### 1. 创建虚拟环境并安装依赖（推荐 Python 3.12）

> [!NOTE]
> 请在普通 Windows 终端使用 **Python 3.12** 运行安装脚本以完整支持 `streamlit` 审核台（Python 3.14 受上游 `altair` 依赖限制暂无法安装 `streamlit`，但全部 PDF 分析、提取、建库、Excel/MD 报告与 `pytest` 测试均可正常运行）。

```powershell
powershell -ExecutionPolicy Bypass -File f:\aifood\knowledge-base\scripts\setup_venv.ps1
```

### 2. 一键运行 Phase 1 离线全链路与自动化测试

```powershell
powershell -ExecutionPolicy Bypass -File f:\aifood\knowledge-base\scripts\run_phase1.ps1
```

该脚本不调用任何付费大模型 API，也不向外部上传书籍原文，依次执行：
1. `analyze`：对主 PDF 执行 11 项全书质量检测，生成 `07_review/pdf_analysis_report.md`。
2. `sample20`：对 20 页代表性样本执行 `01_raw → 02_cleaned → 03_chunks → 05_database/food_knowledge.db → 07_review/sample_20pages_report.md & .xlsx`，并生成 `dry-run` 成本估算。
3. `pytest`：运行全部单元测试。

### 3. 启动 Streamlit 人工审核台

```powershell
powershell -ExecutionPolicy Bypass -File f:\aifood\knowledge-base\scripts\run_review_ui.ps1
```

审核台提供左右分栏对照（左：原文 Chunk、页码、`quality_flags`、`evidence_text`；右：结构化编辑表单与版权/商业发布门禁），支持 **保存修改 / 通过 / 拒绝 / 重新提取** 并自动记录 `review_records` 历史。

---

## 二、目录结构与 SQLite 11 张表说明

- `01_raw/`：逐页原始提取（`pages.jsonl`、`fulltext.md`、`toc.json`、断点状态）。
- `02_cleaned/`：页眉页脚去重、断行修复、跨页拼接及质量标记（`cleaned.jsonl`、`chapters/*.md`）。
- `03_chunks/`：300~800 字（原理放宽至 1200 字）语义分块及前后链指针（`chunks.jsonl`）。
- `05_database/food_knowledge.db`：包含全部 **11 张核心表**：
  1. `books`：书籍元数据、SHA256 与版权状态。
  2. `chapters`：章节路径与起止页码映射。
  3. `chunks`：语义分块、页码溯源、Hash 与 `quality_flags`。
  4. `ingredients`：规范食材实体表。
  5. `ingredient_aliases`：食材别名映射。
  6. `knowledge_items`：8 类结构化知识主表（强绑定 `rights_status`、`review_status`、`commercial_publish`、`risk_level`）。
  7. `knowledge_sources`：原文证据及页码出处溯源表。
  8. `ingredient_relations`：食材关系网（搭配、条件、原理映射）。
  9. `scientific_principles`：跨食材复用的食品科学原理表。
  10. `review_records`：审核操作历史与版本快照表。
  11. `extraction_jobs`：批量抽取调用记录、Token 消耗与成本审计表。
- `07_review/`：质量分析报告、20 页样本 Markdown/Excel 检查表及样本扫描图。

---

## 三、后续全书处理与商业化上线方案

1. **解决主 PDF 扫描版局限**：若主 PDF 实测文字层覆盖率为 0%，建议采用「**干净 EPUB 文字版作为文本底座 + 原版扫描 PDF 的 365 条书签映射精确回标印刷页码**」策略；对书内手绘机理图与复杂数据表，再按需对指定页使用 MinerU / PaddleOCR 补充提取。
2. **分批结构化抽取（Phase 2）**：复制 `.env.example` 为 `.env` 并填入 `LLM_API_KEY` 与 `LLM_DAILY_BUDGET_USD`，先调用 `LLMKnowledgeExtractor.estimate_batch_cost` 确认总预算后再开启并发抽取，利用 `checkpoint_*.json` 支持任意中断续传。
3. **商业发布门禁**：所有从书籍抽取的内容默认锁定 `rights_status = "unverified"`、`commercial_publish = False`。上线微信小程序对外提供付费产品内容前，需通过审核台核验并切换为自主编写原创内容（`original`）或取得正式授权（`licensed`）。
