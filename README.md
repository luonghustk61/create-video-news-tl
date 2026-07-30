# Create Video News TL

Tool local tạo video dọc từ link bài báo: tự lấy nội dung bài viết, chọn ảnh theo từng cảnh, tạo voice, render preview trước rồi mới lưu MP4.

## Tính năng

- Tạo preview trước khi lưu video.
- Tiếng Việt là mặc định; chỉ khi chọn English mới dùng giọng English.
- Voice tiếng Việt dùng VoxCPM2 qua OmniVoice helper local.
- Voice English dùng KittenTTS trong môi trường OmniVoice.
- Độ dài video cân theo voice/kịch bản thực tế, không ép cố định.
- Ảnh ưu tiên từ bài viết; ảnh web chỉ dùng khi đủ khớp entity/keyword.
- Render video dọc 720x1280 với animation pop-up, khung ảnh, sticker, label và caption.

## Cài app

Yêu cầu có Python 3.11+ và FFmpeg trong PATH.

```bat
git clone https://github.com/luonghustk61/create-video-news-tl.git
cd create-video-news-tl
run_app.bat
```

App chạy tại:

```text
http://127.0.0.1:7860
```

## Cài OmniVoice cho voice tự nhiên

Chạy:

```bat
setup_omnivoice_windows.bat
```

Script này sẽ clone `debpalash/OmniVoice-Studio`, chạy setup API và cài thêm:

- `voxcpm>=2.0.3`
- `kittentts`
- `soundfile`

Mặc định script cài OmniVoice vào thư mục `OmniVoice-Studio` cạnh app và cache model vào `.cache`.

Nếu muốn dùng OmniVoice đã cài sẵn ở nơi khác, set biến môi trường trước khi chạy app:

```bat
set OMNIVOICE_STUDIO_DIR=H:\MMO View\OmniVoice-Studio
set OMNIVOICE_CACHE_DIR=H:\MMO View\.cache
run_app.bat
```

## Cách dùng

1. Mở app.
2. Dán link bài báo.
3. Chọn thời lượng, nhịp cảnh và ngôn ngữ voice.
4. Bấm `Tạo preview`.
5. Xem preview trong app.
6. Nếu ưng, bấm `Save video`; app sẽ hiện vị trí file MP4 đã lưu.

## Ghi chú

- Không commit `.venv`, `.work`, `outputs`, `OmniVoice-Studio`, `.cache` hoặc model cache lên GitHub.
- Lần đầu tạo voice VoxCPM2 có thể lâu vì phải tải model lớn.
- Nếu GPU yếu hoặc VoxCPM2 không ổn định, thử set:

```bat
set OMNIVOICE_VOXCPM_DEVICE=cpu
```
