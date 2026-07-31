@echo off
setlocal
cd /d "%~dp0"

rem Uu tien RTX/CUDA va giu toan bo cache tren o D canh project.
set "OMNIVOICE_STUDIO_DIR=%~dp0OmniVoice-Studio"
set "OMNIVOICE_DATA_DIR=D:\Business\AutoGenVid\OmniVoiceData"
set "OMNIVOICE_CACHE_DIR=D:\Business\AutoGenVid\.cache\huggingface\hub"
set "HF_HOME=D:\Business\AutoGenVid\.cache\huggingface"
set "HF_HUB_CACHE=D:\Business\AutoGenVid\.cache\huggingface\hub"
set "TRANSFORMERS_CACHE=D:\Business\AutoGenVid\.cache\huggingface\transformers"
set "TORCH_HOME=D:\Business\AutoGenVid\.cache\torch"
set "XDG_CACHE_HOME=D:\Business\AutoGenVid\.cache"
set "UV_CACHE_DIR=D:\Business\AutoGenVid\.uv-cache"
set "PIP_CACHE_DIR=D:\Business\AutoGenVid\.pip-cache"
set "OLLAMA_MODELS=D:\Business\AutoGenVid\OllamaData\models"
set "OMNIVOICE_VOXCPM_DEVICE=cuda"
set "OMNIVOICE_VOXCPM_STEPS=8"
set "VIDEO_ENCODER=h264_nvenc"
set "NVENC_PRESET=p4"
set "NVENC_CQ=23"

if not exist ".venv\Scripts\python.exe" (
  echo Khong tim thay .venv tren o D. Hay chay scripts\setup_windows.ps1 truoc.
  exit /b 1
)

".venv\Scripts\python.exe" app.py
