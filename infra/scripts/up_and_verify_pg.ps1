param(
    [switch]$ApproveSafety,
    [string]$Reviewer = ""
)

$ErrorActionPreference = 'Stop'

$Root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$ComposeFile = Join-Path $Root 'infra\docker-compose.yml'
$InfraEnvFile = Join-Path $Root 'infra\.env'
$BackendDir = Join-Path $Root 'backend'

# Load infra/.env overrides when present (falls back to docker-compose defaults)
$PgUser = 'aifood'
$PgPass = 'change_me_pg'
$PgDb = 'aifood'
$PgPort = '5432'
if (Test-Path $InfraEnvFile) {
    foreach ($rawLine in Get-Content $InfraEnvFile -Encoding UTF8) {
        $line = $rawLine.Trim()
        if (-not $line -or $line.StartsWith('#') -or ($line -notmatch '=')) { continue }
        $parts = $line -split '=', 2
        $k = $parts[0].Trim()
        $v = $parts[1].Trim().Trim('"').Trim("'")
        switch ($k) {
            'POSTGRES_USER'     { if ($v) { $PgUser = $v } }
            'POSTGRES_PASSWORD' { if ($v) { $PgPass = $v } }
            'POSTGRES_DB'       { if ($v) { $PgDb = $v } }
            'POSTGRES_PORT'     { if ($v) { $PgPort = $v } }
        }
    }
}

$PgAsyncUrl = "postgresql+asyncpg://${PgUser}:${PgPass}@127.0.0.1:${PgPort}/${PgDb}"
$PgPsycopgDsn = "postgresql://${PgUser}:${PgPass}@127.0.0.1:${PgPort}/${PgDb}"

Write-Host '[1/6] 检查 Docker Desktop 运行状态...' -ForegroundColor Cyan
docker info --format '{{.ServerVersion}}' 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host 'Docker Desktop 未运行。请先打开 Docker Desktop（待状态栏变为绿色就绪），再重新执行本脚本。' -ForegroundColor Yellow
    exit 1
}

Write-Host '[2/6] 启动 PostgreSQL 16 (pgvector) 与 Redis 容器...' -ForegroundColor Cyan
docker compose -f $ComposeFile up -d
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host '[3/6] 等待 Postgres 与 Redis 健康就绪...' -ForegroundColor Cyan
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

Write-Host '[4/6] 导入 745 条结构化种子数据至 PostgreSQL 16...' -ForegroundColor Cyan
Push-Location $BackendDir
python -m app.scripts.seed_kb --database-url $PgAsyncUrl
if ($LASTEXITCODE -ne 0) { Pop-Location; exit $LASTEXITCODE }

Write-Host '[5/6] 同步 28 种中式食材 168 条国标与科学补充条目...' -ForegroundColor Cyan
if ($ApproveSafety) {
    if (-not $Reviewer.Trim()) {
        Write-Host '启用 -ApproveSafety 时必须提供 -Reviewer "<审核人姓名>"。' -ForegroundColor Red
        Pop-Location
        exit 1
    }
    python -m app.scripts.sync_cn_supplement --database-url $PgAsyncUrl --approve-safety --reviewer $Reviewer
    if ($LASTEXITCODE -ne 0) { Pop-Location; exit $LASTEXITCODE }
    python -m app.scripts.review_food_safety --database-url $PgAsyncUrl --approve-all --reviewer $Reviewer
    if ($LASTEXITCODE -ne 0) { Pop-Location; exit $LASTEXITCODE }
} else {
    python -m app.scripts.sync_cn_supplement --database-url $PgAsyncUrl
    if ($LASTEXITCODE -ne 0) { Pop-Location; exit $LASTEXITCODE }
}

Write-Host '[6/6] 幂等导入全量 1300 条 pgvector 向量并执行完整性巡检...' -ForegroundColor Cyan
python (Join-Path $Root 'etl\import_pgvector.py') --dsn $PgPsycopgDsn
if ($LASTEXITCODE -ne 0) { Pop-Location; exit $LASTEXITCODE }

python -m app.scripts.check_integrity --database-url $PgAsyncUrl
$rc = $LASTEXITCODE
Pop-Location
exit $rc
