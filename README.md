# 食知方（aifood）

以“合规安全约束为底座 + 知识图谱与 RAG 为内核 + 中医节气与现代食品科学融合”的个性化食养与食材百科微信小程序项目。

## 仓库目录结构

### 规划与上线文档
- [食知方-MVP产品与技术落地方案.md](file:///f:/aifood/%E9%A3%9F%E7%9F%A5%E6%96%B9-MVP%E4%BA%A7%E5%93%81%E4%B8%8E%E6%8A%80%E6%9C%AF%E8%90%BD%E5%9C%B0%E6%96%B9%E6%A1%88.md)：MVP 产品定位、架构、PostgreSQL DDL、API 契约与目录规范
- [知识库建设.md](file:///f:/aifood/%E7%9F%A5%E8%AF%86%E5%BA%93%E5%BB%BA%E8%AE%BE.md)：知识库构建方案与质量治理规范
- [docs/food_safety_review_checklist.md](file:///f:/aifood/docs/food_safety_review_checklist.md)：8 篇食安红线内容人工复核签署清单
- [docs/release_checklist.md](file:///f:/aifood/docs/release_checklist.md)：生产部署与微信小程序提审清单

### 全栈应用与本地基础设施
- `backend/`：FastAPI 后端服务（19 个 OpenAPI 端点、过敏原硬隔离、L1/L2 混合推荐、并行做饭时间线防冲突校验、pgvector 混合检索、`Dockerfile`）
- `miniprogram/`：微信小程序原生 TypeScript 前端（4-Tab + 7 主包页 + 3 分包、L0 工具计算器、防后台漂移多任务计时器）
- `infra/`：Docker Compose 编排（`pgvector/pgvector:pg16` + `redis:7-alpine`，自动初始化 [01_init_db.sql](file:///f:/aifood/infra/postgres/init/01_init_db.sql)）及一键验证脚本 [up_and_verify_pg.ps1](file:///f:/aifood/infra/scripts/up_and_verify_pg.ps1)
- `scripts/`：全链路真实 HTTP 端到端冒烟验证 [smoke_live_e2e.py](file:///f:/aifood/scripts/smoke_live_e2e.py)

### 数据与知识工程
- `etl/`：数据清洗与 `knowledge_chunks` pgvector 导入工具（[import_pgvector.py](file:///f:/aifood/etl/import_pgvector.py)）
- `seed_data/`：首期 745 条全闭合种子数据（100 食材 / 200 菜谱 / 300 搭配 / 80 替代 / 50 科学卡片 / 15 调味配方）与 [validate_seeds.py](file:///f:/aifood/seed_data/validate_seeds.py)
- `knowledge-base/` & `knowledge_processed/`：知识提取管线与结构化样本（大型向量/原书/中间分块已由 `.gitignore` 排除）

---

## 本地快速启动与全栈验收

### 1. 启动后端服务（SQLite 开发零配置模式）
```powershell
Push-Location f:\aifood\backend
python -m app.scripts.seed_kb
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### 2. 启动微信小程序端
1. 使用微信开发者工具打开 `f:\aifood\miniprogram`。
2. 勾选「不校验合法域名」，即可体验完整闭环：`我有食材 → 3套方案 → 并行做饭顺序(多任务计时) → 菜谱详情与三特色问答 → 反馈沉淀`。

### 3. 一键全栈自检命令
```powershell
python f:\aifood\seed_data\validate_seeds.py
python f:\aifood\etl\import_pgvector.py --dry-run
Push-Location f:\aifood\backend; python -m app.scripts.check_integrity; python -m pytest tests -v; Pop-Location
python f:\aifood\scripts\smoke_live_e2e.py
Push-Location f:\aifood\miniprogram; npx tsc --noEmit; npm test; npm run verify; Pop-Location
```

### 4. 启动生产同构容器（PostgreSQL 16 + pgvector + Redis）
```powershell
f:\aifood\infra\scripts\up_and_verify_pg.ps1
```

---

## Git 里程碑标签与回退指南

- `v0.1.0-pre-dev-baseline`：开发前目录骨架与 `.gitignore` 基线
- `v0.2.0-backend-mvp`：FastAPI 后端 MVP 与自动化测试通过
- `v0.3.0-miniprogram-mvp`：微信小程序原生前端 MVP 与 L0 单元测试通过
- `v1.0.0-mvp`：全栈发布就绪版（合并至 `main`）

```powershell
# 查看里程碑标签
git tag -n

# 基于任意基线创建恢复分支（安全不破坏历史）
git checkout -b recover/from-v1 v1.0.0-mvp
```
