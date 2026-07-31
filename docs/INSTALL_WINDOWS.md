# Cài đặt Windows

## Vị trí lưu

Toàn bộ dữ liệu ứng dụng mới phải nằm dưới `D:\Business\AutoGenVid`:

- source: `D:\Business\AutoGenVid\create-video-news-tl`
- Python venv: `...\create-video-news-tl\.venv`
- pip/uv cache: `D:\Business\AutoGenVid\.pip-cache`, `.uv-cache`
- model cache: `D:\Business\AutoGenVid\.cache`
- OmniVoice data: `D:\Business\AutoGenVid\OmniVoiceData`
- project/database/output: trong source trên D.

Các junction nhỏ còn lại ở C chỉ chuyển hướng phần mềm cũ sang D; không chứa bản dữ liệu thứ hai.

## Yêu cầu

- Windows 10/11, NVIDIA driver hoạt động
- Python 3.11/3.12 đặt trên D
- FFmpeg/ffprobe, Ollama
- Git; Node/npm chỉ cần cho phát triển UI

## Cài

```powershell
cd D:\Business\AutoGenVid\create-video-news-tl
$env:ARTICLE_VIDEO_PYTHON='D:\Business\AutoGenVid\python\python.exe'
.\scripts\setup_windows.ps1
.\scripts\check_environment.ps1
.\scripts\start_app.ps1
```

Không chạy `pip install` bằng Python hệ thống. `setup_windows.ps1` dùng venv và cache trên D.

## Cấu hình riêng

Sao chép `config/local.example.yaml` thành `config/local.yaml`. File local bị Git ignore và không chứa secret.
