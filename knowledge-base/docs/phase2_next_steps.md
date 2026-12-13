# 下一阶段（Phase 2）全书处理与上线建议

> 当前 Phase 1 已完成：全书质量检测、文本提取/清洗/分块、SQLite 建库、20 页样本报告、
> Streamlit 审核台、自动化测试，以及一次性的全书 DeepSeek 结构化抽取（详见 README 与
> `07_review/fullbook_extraction_summary.md`）。以下为后续落地建议。

## 一、先解决文本底座问题（最高优先级）

1. **原始 PDF 是纯扫描件**：371 页、0 文字层，尽管文件名含“可搜索版”。
   Phase 1 已用同书高保真 EPUB 文本版 PDF（295 页、100% 文字层）作为内容底座，
   并用原版扫描 PDF 的 365 条书签（`printed = pdf_page - 10`）做页码回标。
2. **下一步二选一**：
   - **A. 以 EPUB 文本为主底座（推荐）**：继续完善“EPUB 页 → 印刷页”的页眉锚点映射；
     对无法识别页眉的页面，用同章节锚点做偏移外推并标记 `mapping_confidence`。
   - **B. 对原版扫描 PDF 做全书 OCR**：本机曾缓存前 83 页 PaddleOCR 结果，质量较差
     （错字、标点丢失明显）。若坚持“忠于原版 PDF”，需接入更高精度 OCR（PaddleOCR PP-StructureV3 /
     MinerU）并整页人工抽检；成本约 1 小时/371 页（CPU）。
3. **图/表补全**：原版扫描 PDF 中的手绘机理图与数据表，建议按“章节 + 表题”定向截取页面图片，
   人工录入或 OCR 后复核，再挂到对应 chunk 的 `tables` 字段。

## 二、知识抽取与审核

1. **已完成**：全书 512 块已用 DeepSeek `deepseek-chat` 抽取 3348 条（成本 $0.6956，全部
   `review_status=pending`、`rights_status=unverified`、`commercial_publish=0`）。
   其中 333 条被标记 `high_risk`（食品安全/健康相关内容），2 条表格类证据无法在原文块逐字定位已降级。
2. **Phase 2 建议**：
   - 先用 `scripts/run_review_ui.ps1` 审核 **高风险 334 条 + 证据降级条目**，再按食材优先级
     审核 `08_exports/ingredient_book_index.json` 中 `priority_chunk_ids` 对应条目。
   - 修订 Prompt：要求“一条知识必须给出可逐字定位的 evidence_text”，降低 `derived` 比例。
   - 为 `ingredient` 类建立别名归一（马铃薯/土豆、番茄/西红柿、青花菜/西兰花），
     并把同义标题合并（当前 3348 条 / 3327 个独立标题，存在少量近重复）。
   - 审核通过后将 `rights_status` 设为 `original`（改写为原创表述）或取得授权后设 `licensed`，
     方可开启 `commercial_publish`。
3. **抽样验收**：建议每个 `type` 随机抽 30 条，人工对照原文页码核对事实、温度、时间与例外条件；
   错误率 >5% 时回到 Prompt/模型层修正后重抽该章节。

## 三、向量检索与小程序接入

1. 用本地 embedding（如 bge-m3 / text2vec）对 512 个 chunk 生成向量，写入 `06_vector/`
   或 Phase 2 的 pgvector；禁止把原文直接上传到外部 embedding API。
2. 检索链路建议：`用户问题 → 向量召回 chunks → 命中 knowledge_items → 附 source_page 引用`。
3. 小程序端只读取 `08_exports/` 中审核通过的结构化数据；`commercial_publish=0` 的条目仅限
   内部测试环境展示，并保留“内容审核中”标识。

## 四、工程与运维

- **成本控制**：批量抽取按 `extract-llm` 分批 + `--priority-only`，每批前 dry-run 核对预算；
  `extraction_jobs` 已记录 Token 与费用，可直接汇总日报。
- **断点续传**：`01_raw/checkpoint_extract.json`、`04_structured/checkpoint_*.json` 已就绪；
  OCR 与 embedding 阶段沿用 `CheckpointManager`。
- **版权合规**：本书为受版权保护出版物。对外商业化前必须完成“改写为原创表述（original）”
  或取得授权（licensed）；`commercial_publish` 门禁已在 Schema 与 DB 双层强制。
- **可复现性**：建议在 Phase 2 开始前对 `05_database/food_knowledge.db` 做一次快照备份，
  并在 CI 中运行 `pytest tests`（当前 6 项测试全部通过）。
