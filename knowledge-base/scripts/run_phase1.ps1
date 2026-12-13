$ErrorActionPreference = 'Stop'
$KbRoot = Split-Path -Parent $PSScriptRoot
$VenvPy = Join-Path $KbRoot '.venv\Scripts\python.exe'
if (Test-Path -LiteralPath $VenvPy) {
    $Py = $VenvPy
} else {
    $Py = 'python'
    Write-Host "[提示] 未检测到 .venv，自动回退使用系统 Python（若需 Streamlit 审核台请先在本机终端执行 scripts\setup_venv.ps1）。" -ForegroundColor Yellow
}

$env:PYTHONPATH = Join-Path $KbRoot 'src'
$env:PYTHONUTF8 = '1'

Write-Host "=== 1. 运行 Phase 1 离线分析与 20 页样本全链路 ===" -ForegroundColor Cyan
& $Py -m kb.cli --root $KbRoot phase1
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "`n=== 2. 运行自动化单元测试 (pytest) ===" -ForegroundColor Cyan
& $Py -m pytest (Join-Path $KbRoot 'tests') -v
exit $LASTEXITCODE
