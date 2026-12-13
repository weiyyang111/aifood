$ErrorActionPreference = 'Stop'
$KbRoot = Split-Path -Parent $PSScriptRoot
$VenvDir = Join-Path $KbRoot '.venv'
$ReqFile = Join-Path $KbRoot 'requirements.txt'

Write-Host "正在使用 Python 3.12 创建独立虚拟环境（兼容 Streamlit 与 PyMuPDF）..." -ForegroundColor Cyan

if (Get-Command uv -ErrorAction SilentlyContinue) {
    uv venv $VenvDir --python 3.12 --seed
    uv pip install --python (Join-Path $VenvDir 'Scripts\python.exe') -r $ReqFile
} elseif (Get-Command py -ErrorAction SilentlyContinue) {
    py -3.12 -m venv $VenvDir
    & (Join-Path $VenvDir 'Scripts\python.exe') -m pip install -r $ReqFile
} else {
    python -m venv $VenvDir
    & (Join-Path $VenvDir 'Scripts\python.exe') -m pip install -r $ReqFile
}

Write-Host "虚拟环境创建与依赖安装完成：$VenvDir" -ForegroundColor Green
