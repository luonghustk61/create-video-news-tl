$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

$env:UV_CACHE_DIR = "D:\Business\AutoGenVid\.uv-cache"
$env:PIP_CACHE_DIR = "D:\Business\AutoGenVid\.pip-cache"
$Python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"

if (-not (Test-Path $Python)) {
    $BootstrapPython = $env:ARTICLE_VIDEO_PYTHON
    if (-not $BootstrapPython) {
        $BootstrapPython = "D:\Business\AutoGenVid\python\python.exe"
    }
    if (-not (Test-Path $BootstrapPython)) {
        throw "Python bootstrap not found on D:. Set ARTICLE_VIDEO_PYTHON to a Python executable stored on D:."
    }
    & $BootstrapPython -m venv (Join-Path $ProjectRoot ".venv")
}

& $Python -m pip install --cache-dir $env:PIP_CACHE_DIR -r requirements.txt
Write-Host "Setup complete. Run: .\scripts\start_app.ps1"
