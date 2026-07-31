$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

$env:UV_CACHE_DIR = "D:\Business\AutoGenVid\.uv-cache"
$env:PIP_CACHE_DIR = "D:\Business\AutoGenVid\.pip-cache"
$env:HF_HOME = "D:\Business\AutoGenVid\.cache\huggingface"
$env:HF_HUB_CACHE = "D:\Business\AutoGenVid\.cache\huggingface\hub"
$env:TRANSFORMERS_CACHE = "D:\Business\AutoGenVid\.cache\huggingface\transformers"
$env:TORCH_HOME = "D:\Business\AutoGenVid\.cache\torch"
$env:XDG_CACHE_HOME = "D:\Business\AutoGenVid\.cache"
$env:OLLAMA_MODELS = "D:\Business\AutoGenVid\OllamaData\models"
$env:OMNIVOICE_STUDIO_DIR = Join-Path $ProjectRoot "OmniVoice-Studio"
$env:OMNIVOICE_DATA_DIR = "D:\Business\AutoGenVid\OmniVoiceData"
$env:OMNIVOICE_CACHE_DIR = "D:\Business\AutoGenVid\.cache\huggingface\hub"
$env:OMNIVOICE_VOXCPM_DEVICE = "cuda"
$env:VIDEO_ENCODER = "h264_nvenc"

& (Join-Path $ProjectRoot ".venv\Scripts\python.exe") app.py
