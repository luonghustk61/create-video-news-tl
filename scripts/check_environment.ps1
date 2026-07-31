$ErrorActionPreference = "Continue"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot
$env:UV_CACHE_DIR = "D:\Business\AutoGenVid\.uv-cache"
$env:PIP_CACHE_DIR = "D:\Business\AutoGenVid\.pip-cache"
$env:HF_HOME = Join-Path $ProjectRoot ".cache\huggingface"
$env:TORCH_HOME = Join-Path $ProjectRoot ".cache\torch"

Write-Host "Project: $ProjectRoot"
Write-Host "Cache: UV=$env:UV_CACHE_DIR PIP=$env:PIP_CACHE_DIR"

$commands = @("ollama", "ffmpeg", "ffprobe", "node", "npm")
foreach ($command in $commands) {
    $resolved = Get-Command $command -ErrorAction SilentlyContinue
    if ($resolved) {
        Write-Host "[OK] $command -> $($resolved.Source)"
    } else {
        Write-Host "[MISSING] $command"
    }
}

& (Join-Path $ProjectRoot ".venv\Scripts\python.exe") --version
ollama list
nvidia-smi --query-gpu=name,memory.total,memory.free,driver_version --format=csv,noheader

& (Join-Path $ProjectRoot ".venv\Scripts\python.exe") (Join-Path $PSScriptRoot "check_environment.py")
