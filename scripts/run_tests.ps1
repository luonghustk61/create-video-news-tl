$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot
$env:UV_CACHE_DIR = "D:\Business\AutoGenVid\.uv-cache"
$env:PIP_CACHE_DIR = "D:\Business\AutoGenVid\.pip-cache"
& (Join-Path $ProjectRoot ".venv\Scripts\python.exe") -m pytest -q tests
