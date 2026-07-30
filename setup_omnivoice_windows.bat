@echo off
setlocal
cd /d "%~dp0"

set "OMNIVOICE_STUDIO_DIR=%~dp0OmniVoice-Studio"
set "OMNIVOICE_CACHE_DIR=%~dp0.cache"

if not exist "%OMNIVOICE_STUDIO_DIR%" (
  git clone https://github.com/debpalash/OmniVoice-Studio.git "%OMNIVOICE_STUDIO_DIR%"
)

cd /d "%OMNIVOICE_STUDIO_DIR%"

set "UV_CACHE_DIR=%OMNIVOICE_CACHE_DIR%\uv"
set "UV_PYTHON_INSTALL_DIR=%OMNIVOICE_CACHE_DIR%\uv-python"
set "HF_HOME=%OMNIVOICE_CACHE_DIR%\huggingface"
set "TRANSFORMERS_CACHE=%OMNIVOICE_CACHE_DIR%\huggingface\transformers"
set "TORCH_HOME=%OMNIVOICE_CACHE_DIR%\torch"
set "XDG_CACHE_HOME=%OMNIVOICE_CACHE_DIR%"
set "OMNIVOICE_DATA_DIR=%~dp0OmniVoiceData"

where bun >nul 2>nul
if errorlevel 1 (
  echo Bun chua duoc cai. Cai Bun truoc: https://bun.sh/
  exit /b 1
)

bun install
bun run setup:api

".venv\Scripts\python.exe" -m pip install "voxcpm>=2.0.3" kittentts soundfile

echo.
echo OmniVoice da san sang tai:
echo %OMNIVOICE_STUDIO_DIR%
echo.
echo App se tu tim OmniVoice-Studio trong thu muc project nay.
