$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

$env:UV_CACHE_DIR = "D:\Business\AutoGenVid\.uv-cache"
$env:PIP_CACHE_DIR = "D:\Business\AutoGenVid\.pip-cache"
$env:HF_HOME = Join-Path $ProjectRoot ".cache\huggingface"
$env:TRANSFORMERS_CACHE = Join-Path $env:HF_HOME "transformers"
$env:TORCH_HOME = Join-Path $ProjectRoot ".cache\torch"
$env:XDG_CACHE_HOME = Join-Path $ProjectRoot ".cache"
$env:OMNIVOICE_STUDIO_DIR = Join-Path $ProjectRoot "OmniVoice-Studio"
$env:OMNIVOICE_CACHE_DIR = Join-Path $ProjectRoot ".cache"
$env:OMNIVOICE_VOXCPM_DEVICE = "cuda"
$env:VIDEO_ENCODER = "h264_nvenc"

& (Join-Path $ProjectRoot ".venv\Scripts\python.exe") app.py
