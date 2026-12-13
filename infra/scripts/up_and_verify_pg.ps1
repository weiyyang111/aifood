$ErrorActionPreference = 'Stop'

$Root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$ComposeFile = Join-Path $Root 'infra\docker-compose.yml'
$BackendDir = Join-Path $Root 'backend'
$PgAsyncUrl = 'postgresql+asyncpg://aifood:change_me_pg@127.0.0.1:5432/aifood'
$PgPsycopgDsn = 'postgresql://aifood:change_me_pg@127.0.0.1:5432/aifood'

Write-Host '[1/5] 检查 Docker Desktop 运行状态...' -ForegroundColor Cyan
docker info --format '{{.ServerVersion}}' 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host 'Docker Desktop 未运行。请先启动 Docker Desktop，再重新执行本脚本。' -ForegroundColor Yellow
    exit 1
}

Write-Host '[2/5] 启动 PostgreSQL 16 (pgvector) 与 Redis 容器...' -ForegroundColor Cyan
docker compose -f $ComposeFile up -d
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host '[3/5] 等待 Postgres 与 Redis 就绪...' -ForegroundColor Cyan
$ready = $false
for ($i = 0; $i -lt 30; $i++) {
    $pgStatus = (docker inspect -f '{{.State.Health.Status}}' aifood-postgres 2>$null)
    $rdStatus = (docker inspect -f '{{.State.Health.Status}}' aifood-redis 2>$null)
    if ($pgStatus -eq 'healthy' -and $rdStatus -eq 'healthy') {
        $ready = $true
        break
    }
    Start-Sleep -Seconds 2
}
if (-not $ready) {
    Write-Host '容器健康检查超时，请查看 docker compose logs。' -ForegroundColor Red
    exit 1
}

Write-Host '[4/5] 导入 745 条结构化种子数据至 PostgreSQL 16...' -ForegroundColor Cyan
Push-Location $BackendDir
python -m app.scripts.seed_kb --database-url $PgAsyncUrl
if ($LASTEXITCODE -ne 0) { Pop-Location; exit $LASTEXITCODE }

Write-Host '[5/5] 导入全量 1300 条 pgvector 向量并执行完整性巡检...' -ForegroundColor Cyan
python (Join-Path $Root 'etl\import_pgvector.py') --dsn $PgPsycopgDsn
if ($LASTEXITCODE -ne 0) { Pop-Location; exit $LASTEXITCODE }

python -m app.scripts.check_integrity --database-url $PgAsyncUrl
$rc = $LASTEXITCODE
Pop-Location
exit $rc
