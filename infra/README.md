# 「食知方」Linux 服务器部署指南

> 适用于 Ubuntu / Debian / Rocky Linux 等任意支持 Docker Engine 与 Docker Compose v2+ 的云服务器（**宿主机无需提前安装 Python 环境**）。

---

## 一、部署前准备

1. 服务器已安装 `docker` 与 `docker compose`（`docker compose version` 可正常输出）。
2. 如需启用体验版 / 正式版微信真机访问：
   - 准备已完成 ICP 备案并解析到本服务器公网 IP 的域名（如 `trial-api.shizhifang.cn` / `api.shizhifang.cn`）；
   - 服务器防火墙 / 云安全组开放 **80**、**443** 端口（`8000` 端口仅监听 `127.0.0.1`，由 Caddy 自动申请并续期 TLS 1.2+ 证书）。
   - 在微信公众平台 → 开发管理 → 服务器域名 中配置对应的 `request` 合法域名。

---

## 二、一键初始化与启动

### 第 1 步：拉取代码并生成随机强密钥配置文件
```bash
git clone <你的仓库地址> aifood && cd aifood
bash infra/scripts/deploy_linux.sh --env staging
```
首次执行若尚未配置密钥，脚本会自动生成 `infra/.env`（随机 24 位数据库密码）与 `backend/.env.staging`（随机 54 位 JWT 密钥），并提醒你填入：
- `WECHAT_APP_SECRET`（微信小程序 AppSecret）
- `LLM_API_KEY`（DeepSeek / Command Code API Key）
- `CORS_ALLOWED_ORIGINS`（默认已含 `https://servicewechat.com`，可按需逗号追加后台管理域）

### 第 2 步：（可选）开启 Caddy 自动 HTTPS
```bash
cp infra/Caddyfile.example infra/Caddyfile
# 编辑 infra/Caddyfile，将示例域名替换为你的真实已备案域名
```

### 第 3 步：一键拉起全栈并导入全部知识库数据
```bash
# 仅启动内部/本地体验栈（PG16 + Redis + Backend）
bash infra/scripts/deploy_linux.sh --env staging --approve-safety --reviewer "杨伟亚"

# 启用 Caddy 自动 HTTPS（体验版真机扫码推荐）
bash infra/scripts/deploy_linux.sh --env staging --https --approve-safety --reviewer "杨伟亚"

# 生产正式上线
bash infra/scripts/deploy_linux.sh --env production --https --approve-safety --reviewer "杨伟亚"
```

---

## 三、常用运维与备份命令

```bash
# 查看容器健康状态与实时日志
docker compose -f infra/docker-compose.prod.yml --env-file infra/.env ps
docker compose -f infra/docker-compose.prod.yml --env-file infra/.env logs -f backend

# 数据库一键冷备（PostgreSQL 逻辑备份）
docker exec aifood-postgres pg_dump -U aifood -d aifood > "backup_$(date +%F).sql"

# 在容器内单独执行完整性巡检
docker compose -f infra/docker-compose.prod.yml --env-file infra/.env exec backend \
  python -m app.scripts.check_integrity
```
