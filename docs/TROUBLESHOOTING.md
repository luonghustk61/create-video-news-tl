# Sửa lỗi

## `No audio was received`

1. Chạy `Invoke-RestMethod http://127.0.0.1:3900/health`.
2. Chạy `.\.venv\Scripts\python.exe scripts\check_omnivoice_samples.py`.
3. Xem `D:\Business\AutoGenVid\OmniVoiceData\integration_logs\backend.log`.
4. Kiểm tra `HF_HUB_CACHE` trỏ tới `D:\Business\AutoGenVid\.cache\huggingface\hub`.

Adapter dùng `/generate`, kiểm tra WAV bằng ffprobe và thử lại một lần. Không còn coi HTTP 200 với body rỗng là thành công.

## Hình không khớp voice

Xem main entity, query, score, source và license trong Storyboard. Bấm **Tìm lại**. Nếu không có candidate ≥80, giữ graphic fallback hoặc upload file đúng. Auto-safe không tự duyệt license không rõ.

## OmniVoice không khởi động

Backend phải chạy với working directory là root repo, không phải thư mục `backend`; wrapper đã xử lý việc này. Kiểm tra port 3900 và migration log. Database luôn có backup trước migration.

## CUDA/NVENC

```powershell
nvidia-smi
ffmpeg -hide_banner -encoders | Select-String h264_nvenc
```

Nếu NVENC không có, renderer tự dùng `libx264`. Tắt app khác chiếm VRAM khi model load chậm.

## Port 7860 bận

App tự tìm từ 7860 đến 7879. Xem URL được in ở terminal.

## Ollama không phản hồi

Chạy `ollama list` và mở Ollama. Không có vision model không làm app crash; media chuyển sang metadata/semantic review.
