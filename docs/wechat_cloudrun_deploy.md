# 「食知方」微信云托管 + 内置 MySQL 8 部署指南（方案 1）

> 适用场景：**零独立服务器、免买域名、免 ICP 备案、免 HTTPS 证书**。小程序通过微信内网专线 `wx.cloud.callContainer` 直连云托管 FastAPI 容器与内置 MySQL 8，容器首次启动会自动建表并导入全量 745 种子 + 168 中式国标补充知识库。

---

## 一、开通微信云托管与内置 MySQL 8

1. 登录 [微信公众平台](https://mp.weixin.qq.com/)（当前小程序 AppID：`wx429ce734fc180893`）→ 左侧 **「开发管理 → 微信云托管」** → 开通服务并创建环境（如 `prod-xxxxxx`）。
2. 在环境内开通 **「数据库（MySQL 8）」**，新建库名 `aifood`（字符集 `utf8mb4`）。
3. 建议开启 **「公网出口（外网访问）」**（供容器调用 DeepSeek / Command Code LLM 接口；如暂不开公网，问答将自动走本地 RAG 规则降级不报错）。

---

## 二、新建服务并配置镜像 & 环境变量

1. **新建服务**：服务名填 **`aifood-backend`**，代码源关联本仓库 `develop` 分支，**Dockerfile 路径** 填 **`Dockerfile.cloudrun`**，端口 **`8000`**。
2. **开启内网环境信息/数据库注入**：
   - 云托管会自动向容器注入 `MYSQL_ADDRESS`、`MYSQL_USERNAME`、`MYSQL_PASSWORD`；后端已通过 `resolved_database_url` 自动识别并组装 `mysql+aiomysql://...?charset=utf8mb4`。
   - 开启微信云托管 **「免鉴权 / 开放接口服务」**（使云托管网关向后端自动注入真实 `X-WX-OPENID` 请求头）。
3. **在服务「环境变量」面板添加以下配置**：

| 变量名 | 示例值 | 说明 |
|---|---|---|
| `APP_ENV` | `production` | 启用生产安全门控 |
| `APP_DEBUG` | `false` | 禁止对外暴露内部异常堆栈 |
| `ALLOW_DEV_WX_LOGIN` | `false` | 关闭本地开发兜底登录 |
| `TRUST_WX_CLOUDRUN_HEADERS` | `true` | 信任云托管网关注入的 `X-WX-OPENID` |
| `MYSQL_DATABASE` | `aifood` | 对应你新建的 MySQL 数据库名 |
| `REDIS_REQUIRED` | `false` | MVP 单副本阶段使用内存缓存（免配 Redis） |
| `AUTO_INIT_DB` | `true` | 首次启动自动建 18 张表 |
| `AUTO_SEED_ON_EMPTY` | `true` | 空库冷启动自动导入 745 种子 + 168 中式国标 |
| `AUTO_APPROVE_SAFETY_REVIEWER` | `杨伟亚` | 可选：冷启动一并实名签发全部食安红线 |
| `JWT_SECRET_KEY` | *(随机 ≥32 位字符串)* | 可用 `python -c "import secrets; print(secrets.token_urlsafe(40))"` 生成 |
| `CORS_ALLOWED_ORIGINS` | `https://servicewechat.com` | 仅放行微信小程序域 |
| `LLM_API_KEY` | *(你的 DeepSeek Key)* | 用于 L2/L3 智能推荐与问答 |
| `LLM_BASE_URL` | `https://api.commandcode.ai/provider/v1` | 与本地验证一致 |
| `LLM_MODEL` | `deepseek/deepseek-v4.1-flash` | 与本地验证一致 |

4. 点击 **「构建并部署」**，等待容器健康检查通过（首次启动冷建库约需 5~10 秒）。可在云托管日志确认出现 `/health` 200 响应。

---

## 三、关联小程序前端并上传体验版

1. 打开 [miniprogram/services/config.ts](file:///f:/aifood/miniprogram/services/config.ts#L9-L13)，将你创建好的微信云托管环境 ID 填入 `CLOUDRUN_CONFIG.envId`：
   ```ts
   export const CLOUDRUN_CONFIG: CloudRunConfig = {
     enabledEnvs: ["trial", "release"],
     envId: "prod-xxxxxx", // 替换为你的真实云托管环境 ID
     serviceName: "aifood-backend",
   };
   ```
   > 本地开发者工具（`develop`）依然继续直连你电脑的 `http://127.0.0.1:8000/api/v1` 调试，互不干扰！
2. 在微信开发者工具点击 **「上传」** → 在微信公众平台版本管理设置为 **「体验版」** → 用手机微信扫码即可直接真机畅玩（**无需购买域名、无需 ICP 备案、无需填写合法域名白名单**）。
