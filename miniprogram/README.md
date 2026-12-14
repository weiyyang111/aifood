# 食知方 WeChat MiniProgram（原生小程序端）

本目录为「食知方」微信小程序原生 TypeScript 前端工程，完整对接 FastAPI 后端 `/api/v1`（已于 `v0.2.0-backend-mvp` 验收通过）。

## 目录结构

- `app.json` / `app.ts` / `app.wxss`：全局应用配置（4-Tab 导航 + 3 分包）、启动登录态与全局设计 Token
- `services/`：API 网关封装（`request.ts` 含 `40101` 并发静默重登锁）、微信登录态与配额同步（`auth.ts`）、类型化接口（`api.ts`）、漏斗埋点（`tracker.ts`）
- `utils/`：零网络依赖 L0 本地模块——厨房计算器与分量非线性换算（`calculator.ts`）、基于绝对时间戳防后台漂移的多任务倒计时器（`timer-manager.ts`）
- `components/`：`ai-disclaimer`（AI 合规与食安免责提示）、`ingredient-picker`（联想/别名/拼音点选 + 二期灰态入口）、`recipe-card`、`timer-floating-bar`
- `pages/`（主包 7 页）：首页 `index`、推荐方案 `recommend-result`、并行做饭顺序 `cooking-schedule`、菜谱详情 `recipe-detail`、食材与科学库 `library`、我的家庭与忌口 `family`、我的 `profile`
- `subpackages/`（分包 3 组）：`scene`（今天吃什么 10 场景）、`science`（食材 10 维档案与厨房科学 7 段卡片）、`tools`（5 大实用计算器）

## 本地开发与联调

1. 启动本地 FastAPI 后端（默认 `http://127.0.0.1:8000`）：
   ```powershell
   Push-Location f:\aifood\backend
   & 'C:\Python314\python.exe' -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
   ```
2. 使用**微信开发者工具**导入目录 `f:\aifood\miniprogram`，在详情 → 本地设置中勾选 **「不校验合法域名、web-view（业务域名）、TLS 版本以及 HTTPS 证书」**。
3. 真机调试或上线前，请将 [services/config.ts](services/config.ts) 中的 `API_BASE_URL` 改为已备案 HTTPS 域名，并补充正式 `appid` 与 TabBar 图标。

## 类型检查、单元测试与结构校验

```powershell
Push-Location f:\aifood\miniprogram
npx tsc --noEmit
npm test
npm run verify
```
