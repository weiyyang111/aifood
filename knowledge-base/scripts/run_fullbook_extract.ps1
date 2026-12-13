param(
    [switch]$Live,
    [switch]$PriorityOnly,
    [int]$BatchSize = 50,
    [int]$Offset = 0,
    [int]$Limit = 0,
    [string]$JobId = "fullbook_live_v1"
)

$ErrorActionPreference = 'Stop'
$KbRoot = Split-Path -Parent $PSScriptRoot
$VenvPy = Join-Path $KbRoot '.venv\Scripts\python.exe'
$Py = if (Test-Path -LiteralPath $VenvPy) { $VenvPy } else { 'python' }

$env:PYTHONPATH = Join-Path $KbRoot 'src'
$env:PYTHONUTF8 = '1'

$argsList = @('-m', 'kb.cli', '--root', $KbRoot, 'extract-llm', '--batch-size', "$BatchSize", '--offset', "$Offset", '--job-id', $JobId)
if ($Limit -gt 0) { $argsList += @('--limit', "$Limit") }
if ($PriorityOnly) { $argsList += '--priority-only' }
if ($Live) {
    Write-Host "[LIVE 模式] 将按 .env 配置调用大模型 API 并受每日预算上限保护..." -ForegroundColor Yellow
    $argsList += '--live'
} else {
    Write-Host "[DRY-RUN 模式] 仅测算分批规模与费用预估，不发起任何外部 API 请求。" -ForegroundColor Cyan
}

& $Py @argsList
exit $LASTEXITCODE
