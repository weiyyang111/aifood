# SQLite 数据库结构说明（`05_database/food_knowledge.db`）

本库遵循《知识库建设.md》第 9.7 节与第 10 章商业版权治理要求，共 **11 张核心表**。
所有表均由 `src/kb/database.py` 中的 `SCHEMA_DDL` 自动创建，UTF-8 文本以 JSON 字符串列存放，
Windows 中文路径可直接使用（连接串使用 `str(Path)`）。

## 一、实体关系总览

```text
books 1──n chapters
books 1──n chunks
chunks 1──n knowledge_items（通过 source_chunk_id 逻辑关联，非强制外键）
knowledge_items 1──n knowledge_sources
knowledge_items 1──n review_records
knowledge_items n──m ingredients（通过 knowledge_items.ingredients_json + ingredient_relations）
ingredients 1──n ingredient_aliases
knowledge_items 1──n scientific_principles（原理类条目或带 scientific_mechanism 的条目自动登记）
extraction_jobs：每次批量抽取的分块级调用日志（成本、Token、状态）
```

## 二、逐表字段

### 1. `books` 书籍主表

| 字段 | 类型 | 说明 |
|---|---|---|
| id | INTEGER PK | 自增主键 |
| book_id | TEXT UNIQUE | 书籍业务编号，如 `MCG_VEG_001` |
| title | TEXT | 书名 |
| file_path | TEXT | 文本来源文件绝对路径 |
| sha256 | TEXT | 来源文件 SHA256（原始 PDF 或文本层 PDF） |
| total_pages | INTEGER | 物理页数；只增不减（`MAX()` 保护） |
| rights_status | TEXT | `unverified / internal_only / licensed / original` |
| created_at | TEXT | UTC ISO 时间 |

### 2. `chapters` 章节表

| 字段 | 类型 | 说明 |
|---|---|---|
| id | INTEGER PK | 自增主键 |
| book_id | TEXT | 关联书籍 |
| chapter_path | TEXT | 章节路径（`chapter 2 · 常见蔬菜` 等） |
| start_pdf_page / end_pdf_page | INTEGER | 该章节覆盖的源 PDF 页码 |
| UNIQUE(book_id, chapter_path) | | 章节去重 |

### 3. `chunks` 语义分块表

| 字段 | 类型 | 说明 |
|---|---|---|
| chunk_id | TEXT UNIQUE | 形如 `MCG_VEG_001_000001` |
| book_id / chapter_path | TEXT | 归属信息 |
| pdf_pages_json | TEXT(JSON) | 源 PDF 页码列表 |
| printed_pages_json | TEXT(JSON) | 印刷页码列表（由页眉/目录偏移回标） |
| content | TEXT | 分块正文 |
| content_hash | TEXT | 正文 SHA256 前 16 位 |
| previous_chunk / next_chunk | TEXT | 双向链表指针，支持上下文扩展检索 |
| quality_flags_json | TEXT(JSON) | `contains_figure_caption / cross_page_merged / contains_table ...` |
| ingredients_json / topics_json | TEXT(JSON) | 规则识别出的食材与主题元数据 |

### 4. `ingredients` / 5. `ingredient_aliases` 食材与别名

- `ingredients(name UNIQUE, category, created_at)`：规范食材实体。
- `ingredient_aliases(ingredient_id FK, alias, UNIQUE(ingredient_id, alias))`：别名映射（如 马铃薯→土豆、番茄→西红柿）。

### 6. `knowledge_items` 结构化知识主表

八类知识统一存放在此表，通过 `type` 区分：
`ingredient / flavor / pairing / cooking / processing / storage / problem / principle`。

| 字段组 | 字段 | 说明 |
|---|---|---|
| 主键 | id, item_uid UNIQUE | `item_uid = KI_<fingerprint>` |
| 内容 | title, knowledge, scientific_mechanism | 核心知识文字 |
| 结构 | ingredients_json, aliases_json, operation_steps_json, conditions_json, exceptions_json, temperature, duration, related_ingredients_json, related_principles_json, user_questions_json, keywords_json | 便于小程序直接渲染 |
| 溯源 | source_book, source_page, source_chunk_id, evidence_text, evidence_type | `evidence_type`: explicit / derived / recipe_verified / ai_creative / editorial_example |
| 治理 | risk_level, rights_status, review_status, commercial_publish | 安全与版权红线 |
| 去重 | content_fingerprint UNIQUE | `type + title + knowledge + chunk_id` 的 SHA256 前 24 位 |

**商业发布门禁**（Pydantic 与数据库双层校验）：
`commercial_publish=1` 仅当 `rights_status ∈ {licensed, original}` 且 `review_status=approved` 时成立；
审核写入时若条件不满足会自动强制回落为 0。

### 7. `knowledge_sources` 溯源表

每条知识入库时同步写入一行：`source_book / source_page / source_chunk_id / evidence_text / evidence_type`，
用于“答案 → 知识条目 → 原文证据 → 页码”的完整回溯。

### 8. `ingredient_relations` 食材关系表

`(source_ingredient, relation_type, target_entity, condition_text, source_chunk_id, evidence_type)`，
其中 `relation_type` 复用知识类型（cooking / pairing / storage ...），并受唯一约束去重。

### 9. `scientific_principles` 科学原理表

`name UNIQUE, mechanism, related_ingredients_json, source_chunk_id`；
原理类条目或带 `scientific_mechanism` 的条目自动登记，便于跨食材复用。

### 10. `review_records` 审核历史表

| 字段 | 说明 |
|---|---|
| knowledge_item_id | 关联知识条目 |
| action | `edit / approve / reject / reextract` |
| previous_status / new_status | 状态迁移 |
| reviewer / comment | 审核人与备注 |
| snapshot_json | 审核前完整行快照（可回滚/追责） |
| created_at | UTC 时间 |

### 11. `extraction_jobs` 抽取任务日志

`job_id, chunk_id, model_name, status(success/failed/dry_run), prompt_tokens, completion_tokens,
estimated_cost_usd, items_extracted, error_message`，用于成本审计、失败重试与断点恢复。
`UNIQUE(job_id, chunk_id)` 保证同一任务同一分块不重复计费。

## 三、连接与查询示例

```python
from pathlib import Path
from kb.database import KnowledgeDatabase

db = KnowledgeDatabase(Path("05_database/food_knowledge.db"))
print(db.list_tables())                     # 11 张表
item = db.list_knowledge_items("pending")[0]
chunk = db.get_chunk(item["source_chunk_id"])   # 原文与页码
print(db.get_review_history(item["id"]))        # 审核历史
```

## 四、当前已知限制

- 表结构未建二级索引；全量 3k+ 条目下查询仍可接受，进入 Phase 2 后建议为
  `knowledge_items(type, review_status)`、`knowledge_sources(source_chunk_id)` 增加索引。
- `source_chunk_id` 为逻辑关联，未加外键，便于先抽取后补 chunk 的流水线。
- `printed_page` 的回标精度取决于页眉识别质量，详见 `07_review/pdf_analysis_report.md`。
