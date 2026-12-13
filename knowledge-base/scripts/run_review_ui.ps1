$ErrorActionPreference = 'Stop'
$KbRoot = Split-Path -Parent $PSScriptRoot
$VenvPy = Join-Path $KbRoot '.venv\Scripts\python.exe'
$Py = if (Test-Path -LiteralPath $VenvPy) { $VenvPy } else { 'python' }
$App = Join-Path $KbRoot 'review_app\app.py'
$env:PYTHONUTF8 = '1'

& $Py -c "import streamlit" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "[错误] 当前 Python 环境未安装 streamlit。请先在普通 Windows 终端运行: powershell -ExecutionPolicy Bypass -File f:\aifood\knowledge-base\scripts\setup_venv.ps1" -ForegroundColor Red
    exit 1
}

Write-Host "启动 Streamlit 食品科学知识审核台..." -ForegroundColor Cyan
& $Py -m streamlit run $App
