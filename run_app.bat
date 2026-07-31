@echo off
setlocal
cd /d "%~dp0"

rem Uu tien RTX/CUDA va giu toan bo cache tren o D canh project.
set "OMNIVOICE_STUDIO_DIR=%~dp0OmniVoice-Studio"
set "OMNIVOICE_CACHE_DIR=%~dp0.cache"
set "HF_HOME=%~dp0.cache\huggingface"
set "TRANSFORMERS_CACHE=%~dp0.cache\huggingface\transformers"
set "TORCH_HOME=%~dp0.cache\torch"
set "XDG_CACHE_HOME=%~dp0.cache"
set "UV_CACHE_DIR=D:\Business\AutoGenVid\.uv-cache"
set "OMNIVOICE_VOXCPM_DEVICE=cuda"
set "OMNIVOICE_VOXCPM_STEPS=8"
set "VIDEO_ENCODER=h264_nvenc"
set "NVENC_PRESET=p4"
set "NVENC_CQ=23"

if not exist ".venv\Scripts\python.exe" (
  py -3 -m venv .venv
)

".venv\Scripts\python.exe" -m pip install -r requirements.txt
".venv\Scripts\python.exe" app.py
