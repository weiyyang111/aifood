# 食有方 Backend（FastAPI）

本目录为“食有方”后端服务的开发前骨架，结构对齐 `食有方-MVP产品与技术落地方案.md` 第 6 章。

## 目录结构

- `app/api/v1/`：REST API 路由（认证、档案、每日建议、AI 问答、食材库、知识检索等）
- `app/core/`：配置、安全鉴权、依赖注入、日志等核心模块
- `app/middlewares/`：请求追踪、限流、异常拦截等中间件
- `app/models/`：SQLAlchemy ORM 数据模型
- `app/schemas/`：Pydantic 请求与响应模型
- `app/services/rule_engine/`：确定性食养/禁忌规则引擎（优先级高于 AI 生成）
- `app/services/ai_orchestrator/`：LLM 编排、提示词装配与安全兜底
- `app/services/rag/`：pgvector 混合检索与证据引用装配
- `app/scripts/`：数据初始化与运维脚本
- `alembic/`：数据库迁移脚本
- `tests/`：单元测试与接口集成测试

## 本地配置

复制 `.env.example` 为 `.env` 后再启动本地基础设施与服务（`.env` 已被根 `.gitignore` 忽略）。
