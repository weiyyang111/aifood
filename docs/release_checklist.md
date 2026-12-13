# 「食有方」MVP 上线与生产交付检查清单（Release Checklist）

> **目标里程碑**：`v1.0.0-mvp`  
> **基准文档**：[食有方-MVP产品与技术落地方案.md](file:///f:/aifood/%E9%A3%9F%E6%9C%89%E6%96%B9-MVP%E4%BA%A7%E5%93%81%E4%B8%8E%E6%8A%80%E6%9C%AF%E8%90%BD%E5%9C%B0%E6%96%B9%E6%A1%88.md)

---

## 一、微信小程序平台与合规配置

- [ ] **服务类目**：在微信公众平台后台申请并审核通过「生活服务 - 菜谱 / 餐饮信息服务」及对应类目。
- [ ] **真实 AppID / Secret**：
  - 将 [project.config.json](file:///f:/aifood/miniprogram/project.config.json) 中的 `appid` 由 `touristappid` 替换为正式微信小程序 AppID。
  - 在生产环境 `backend/.env` 中配置 `WECHAT_APP_ID`、`WECHAT_APP_SECRET` 并设置 `ALLOW_DEV_WX_LOGIN=false`。
- [ ] **HTTPS 合法域名白名单**：
  - 在微信公众平台 → 开发管理 → 服务器域名中添加生产 `request` 合法域名（已备案 TLS 1.2+）。
  - 将 [miniprogram/services/config.ts](file:///f:/aifood/miniprogram/services/config.ts) 中的 `API_BASE_URL` 更新为 `https://<your-domain>/api/v1`。
- [ ] **内容安全与 AI 合规**：
  - 确认生产 `WECHAT_APP_ID` + `WECHAT_APP_SECRET` 已激活 `msgSecCheck` v2 实时拦截（见 [content_safety.py](file:///f:/aifood/backend/app/middlewares/content_safety.py)）。
  - 确认推荐方案、做饭顺序、菜谱问答、科普追问页面底部已统一展示 `<ai-disclaimer>` 组件。

## 二、后端生产环境与数据库（PostgreSQL 16 + Redis）

- [ ] **环境变量安全（`backend/.env`）**：
  - 修改 `JWT_SECRET_KEY` 为 32+ 位高强度随机密钥。
  - 配置生产 `DATABASE_URL`（`postgresql+asyncpg://...`）、`REDIS_URL`（`REDIS_REQUIRED=true`）、`LLM_API_KEY`、`LLM_BASE_URL` 与 `LLM_MODEL`。
- [ ] **Docker 一键初始化与全量向量导入**：
  - 启动 Docker Desktop 或服务器 Docker Engine 后执行：
    ```powershell
    f:\aifood\infra\scripts\up_and_verify_pg.ps1
    ```
- [ ] **食安红线复核**：
  - 对照 [food_safety_review_checklist.md](file:///f:/aifood/docs/food_safety_review_checklist.md) 逐条核验 8 篇 `food_safety_critical` 科普文章并执行 `review_food_safety.py` 实名签署。

## 三、自动化验收门禁（全部应为 0 错误）

```powershell
# 1. 种子数据巡检
python f:\aifood\seed_data\validate_seeds.py

# 2. ETL pgvector 向量矩阵校验
python f:\aifood\etl\import_pgvector.py --dry-run

# 3. 后端完整性检查与全部 27 个自动化测试
Push-Location f:\aifood\backend
python -m app.scripts.check_integrity
python -m pytest tests -v
Pop-Location

# 4. 真实 uvicorn 端到端 HTTP 冒烟
python f:\aifood\scripts\smoke_live_e2e.py

# 5. 小程序 TypeScript 类型检查、L0 单测与结构/体积核验
Push-Location f:\aifood\miniprogram
npx tsc --noEmit
npm test
npm run verify
Pop-Location
```

## 四、版本发布与紧急回退

- 稳定发布分支：`main`（发布标签 `v1.0.0-mvp`）
- 历史里程碑标签：
  - `v0.1.0-pre-dev-baseline`：开发前基线与骨架
  - `v0.2.0-backend-mvp`：FastAPI 后端 MVP
  - `v0.3.0-miniprogram-mvp`：微信小程序原生前端 MVP
  - `v1.0.0-mvp`：全栈加固与上线就绪版
- 紧急回退示例：`git checkout -b hotfix/rollback v1.0.0-mvp`
