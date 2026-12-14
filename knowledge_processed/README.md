# 「食知方」《食物与厨艺》知识库 ETL 清洗与示范提炼产物

> **数据来源**：`E:\teachers\home-food-science\docs\knowledge_base_epub_v2`（哈洛德·马基《食物与厨艺》三卷干净 EPUB 语义分块 + 1024 维 `text-embedding-v4` 向量）  
> **参考规范**：[食知方-MVP产品与技术落地方案.md](file:///f:/aifood/食知方-MVP产品与技术落地方案.md)

---

## 一、目录产物清单

| 文件 / 目录 | 说明 | 规模 / 状态 |
|---|---|---|
| `knowledge_chunks_clean.jsonl` | 繁转简（`OpenCC tw2sp`）+ 大陆厨房词表归一化 + 去除版权/ISBN/纯历史段后的干净 RAG 知识块，字段对齐第四章 `knowledge_chunks` 表 | **1,300 条**（原始 1,448 过滤 148；`approved`: 1,217 / `draft`: 83） |
| `knowledge_embeddings_clean.npy` | 与 `knowledge_chunks_clean.jsonl` 行号严格 1:1 对齐的向量矩阵 | `(1300, 1024)` `float32` |
| `etl_report.json` | 过滤统计、各卷分布、食安待审数量及高频食材覆盖率统计 | JSON 报告 |
| `dify_export/*.md` | 可直接上传 **Dify 知识库** 的三卷干净简体分段 Markdown（已剔除待审食安高危块） | 3 个文件共 1,217 块 |
| `dify_export/food_safety_pending_review.md` | 命中食安红线词（龙葵素、皂苷、米酵菌酸、安全温度等）的隔离待审清单 | **83 条** (`review_status = draft`) |
| `sample_ingredient_evidence.json` | 以 10 种高频食材为驱动从清洗库反查抽出的 Top 5 科学依据包 | 10 种食材 × Top 5 |
| `sample_ingredients_from_book.json` | 基于上述依据原创改写、对齐 `ingredients` DDL 10 维度结构的示范档案 | 5 种核心食材（土豆/西红柿/洋葱/鸡蛋/牛肉） |

---

## 二、版权与食安合规红线

1. **版权隔离**：`knowledge_chunks_clean.jsonl` 与 `dify_export/*.md` 仅用于**后端 RAG 检索及内部结构化提炼**（已打标记 `INTERNAL_RAG_ONLY_DO_NOT_DISPLAY_VERBATIM`），前端小程序绝不直接原文展示大段书籍摘录。
2. **食安人工门禁**：83 条触发食品安全敏感词的知识块在导出时已强制标记 `safety_level: "food_safety_critical"`、`review_status: "draft"`，并隔离至 `dify_export/food_safety_pending_review.md`，须人工复核后才允许上线进入检索。

---

## 三、常用命令行操作

```powershell
# 1. 重新执行《食物与厨艺》三卷 EPUB ETL 清洗与向量重对齐
python f:\aifood\etl\build_knowledge_chunks.py

# 2. 本地校验 PostgreSQL DDL 兼容性与向量矩阵对齐（不连库）
python f:\aifood\etl\import_pgvector.py --dry-run

# 3. 正式导入 PostgreSQL 16 (pgvector) knowledge_chunks 表（需先安装 psycopg[binary]）
python f:\aifood\etl\import_pgvector.py --dsn "postgresql://postgres:password@localhost:5432/shiyoufang"

# 4. 抽取目标食材的科学依据证据包
python f:\aifood\etl\extract_ingredient_dossier.py
```
