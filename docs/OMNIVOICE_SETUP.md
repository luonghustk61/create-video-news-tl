# OmniVoice Setup

Ứng dụng dùng FastAPI backend thật của OmniVoice Studio:

```text
D:\Business\AutoGenVid\create-video-news-tl\OmniVoice-Studio\backend\main.py
http://127.0.0.1:3900/generate
```

Wrapper tự khởi động ẩn, chạy từ repo root, ép data/cache/temp về D và ưu tiên CUDA. Health thành công phải trả device `cuda (NVIDIA GeForce RTX 3060)`.

## Voice profile

Danh sách đọc trực tiếp từ `OmniVoiceData\omnivoice.db`. Một project dùng cùng `profile_id` và seed cho mọi scene. Nếu chưa có reference hợp pháp, dùng profile mặc định hoặc thêm profile trong OmniVoice Studio.

Không tự tải giọng người khác trên mạng. Chỉ dùng reference do người dùng sở hữu hoặc được phép.

## Smoke test

```powershell
.\.venv\Scripts\python.exe scripts\check_omnivoice_samples.py
ffprobe .work\omnivoice-smoke\vi.wav
ffprobe .work\omnivoice-smoke\en.wav
```

Audio được cache theo hash của speech, profile, ngôn ngữ, seed và phiên bản adapter.
