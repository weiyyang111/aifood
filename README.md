# 食有方（aifood）

以“合规安全约束为底座 + 知识图谱与 RAG 为内核 + 中医节气与现代食品科学融合”的个性化食养与食材百科微信小程序项目。

## 仓库目录结构

### 规划与研究文档（根目录）
- `食有方-MVP产品与技术落地方案.md`：MVP 产品定位、架构、数据模型、API 契约与目录规范
- `知识库建设.md`：知识库构建方案与质量治理规范
- `ChatGPT-推荐小程序名字!-20261213-0346.md`：命名调研记录

### 开发前应用骨架（Pre-Dev Scaffold）
- `backend/`：FastAPI 后端服务骨架（`app/api/v1`、`core`、`middlewares`、`models`、`schemas`、`services/{rule_engine,ai_orchestrator,rag}`、`scripts`、`alembic`、`tests`）
- `miniprogram/`：微信小程序原生端骨架（`services`、`utils`、`components`、`pages`、`subpackages`）
- `infra/`：本地基础服务编排（`docker-compose.yml` 含 `pgvector/pgvector:pg16` 与 `redis:7-alpine`，以及 `postgres/init/`）

### 数据与知识工程（现有目录保持原位）
- `etl/`：数据清洗与结构化处理脚本
- `seed_data/`：初始化种子数据
- `knowledge-base/`：知识库处理管线代码与评测脚本（原始书籍与衍生大文件已由 `.gitignore` 排除）
- `knowledge_processed/`：清洗报告与结构化样例（版权原文摘录、全量分块与 `.npy` 向量已由 `.gitignore` 排除）

---

## Git 协作、更新与回退指南

### 1. 分支与基线策略
- `main`：稳定主分支（基线标签：`v0.1.0-pre-dev-baseline`）
- `develop`：日常开发集成分支（默认工作分支）
- `feat/<模块名>` / `fix/<问题名>`：从 `develop` 拉取特性分支，验证通过后合并回 `develop`

### 2. 日常提交与新功能更新
```powershell
# 查看当前状态与改动
git status

# 从 develop 创建功能分支
git checkout develop
git checkout -b feat/rule-engine

# 分批暂存并提交
git add <files>
git commit -m "feat(rule-engine): add pregnancy contraindication rules"
```

### 3. 常用回退与恢复命令

#### 场景 A：放弃未暂存的本地修改
```powershell
# 恢复单个文件到最近一次提交状态
git checkout -- <file>

# 丢弃所有已追踪文件的未提交修改（谨慎使用）
git restore .
```

#### 场景 B：已 `git add` 但尚未 `git commit`，撤出暂存区
```powershell
git reset HEAD <file>
```

#### 场景 C：安全撤销某次已提交的改动（保留提交历史，适合多人/已推送分支）
```powershell
git log --oneline -n 10
git revert <commit-hash>
```

#### 场景 D：回退到开发前初始基线 `v0.1.0-pre-dev-baseline`
```powershell
# 1) 推荐：基于基线标签新建恢复分支（不破坏现有提交记录）
git checkout -b recover/from-baseline v0.1.0-pre-dev-baseline

# 2) 仅在确认要丢弃当前分支后续本地提交时使用硬回退
git reset --hard v0.1.0-pre-dev-baseline
```

### 4. 安全边界提醒
- 禁止提交 `.env`、`*.key`、`*.pem`、`.venv/`、`*.pdf`、`*.npy`、数据库文件与原书版权分块。
- 若发现敏感或超大文件被误暂存，请先执行 `git reset HEAD <file>` 并检查 `.gitignore` 后再提交。
