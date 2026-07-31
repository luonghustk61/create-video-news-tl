$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot
$env:UV_CACHE_DIR = "D:\Business\AutoGenVid\.uv-cache"
$env:PIP_CACHE_DIR = "D:\Business\AutoGenVid\.pip-cache"
$env:HF_HOME = "D:\Business\AutoGenVid\.cache\huggingface"
$env:HF_HUB_CACHE = "D:\Business\AutoGenVid\.cache\huggingface\hub"
$env:OLLAMA_MODELS = "D:\Business\AutoGenVid\OllamaData\models"
& (Join-Path $ProjectRoot ".venv\Scripts\python.exe") -m pytest -q tests
