# Article Video Tool

Công cụ local-first biến URL bài báo bóng đá thành video dọc có facts, kịch bản, storyboard, media có nguồn, một giọng OmniVoice xuyên suốt, subtitle ASS và MP4 render bằng FFmpeg/NVENC.

## Tính năng chính

- Trích bài bằng Trafilatura, DOM fallback và Playwright fallback tùy chọn.
- Facts có câu trích nguồn, URL, confidence và trạng thái kiểm chứng.
- Mọi câu thông tin trong kịch bản gắn `fact_ids`; câu unsupported chặn render.
- Thời lượng tự động theo số fact hoặc cố định với tốc độ đọc Việt/Anh.
- Storyboard 3–6,5 giây/cảnh; `display_text` tách khỏi `speech_text`.
- Article media → Wikimedia → Openverse → graphic fallback an toàn.
- Hiện score, nguồn, license; cho tìm lại và upload media thủ công.
- OmniVoice chạy local trên RTX, cùng profile/seed cho toàn video.
- FFmpeg tạo SFX local, animation đa dạng, ASS, H.264/AAC 1080×1920.
- SQLite giữ toàn bộ trạng thái sau khi đóng app.

Không cần OpenAI API, Anthropic API hay dịch vụ trả phí.

## Chạy nhanh trên máy hiện tại

```powershell
cd D:\Business\AutoGenVid\create-video-news-tl
.\scripts\check_environment.ps1
.\scripts\start_app.ps1
```

Mở `http://127.0.0.1:7860`.

Nếu chưa có `.venv` trên D:

```powershell
$env:ARTICLE_VIDEO_PYTHON='D:\Business\AutoGenVid\python\python.exe'
.\scripts\setup_windows.ps1
```

Script không tự cài Python vào C. Package và cache mới được giữ trong `D:\Business\AutoGenVid`.

## Quy trình sử dụng

1. Dán URL và chọn quốc gia/ngôn ngữ, thời lượng, nhịp.
2. Chọn một voice có nhãn OmniVoice, bấm nghe thử.
3. Bấm **Phân tích nguồn, facts và kịch bản**.
4. Kiểm tra các tab Nguồn, Facts, Kịch bản và Storyboard.
5. Tìm lại hoặc upload media ở cảnh chưa phù hợp; có thể dùng graphic an toàn.
6. Sửa cách phát âm nếu cần, rồi tạo voice cho toàn storyboard.
7. Mở tab Kiểm tra cuối và render MP4 bằng GPU.

## Ollama

Ứng dụng tự chọn model đã cài theo ưu tiên trong `article_video/discovery.py`. Máy hiện tại dùng `gemma4:e4b` cho text/vision fallback. Để ghim model:

```yaml
# config/local.yaml
ollama:
  text_model: gemma4:e4b
  vision_model: gemma4:e4b
```

## OmniVoice

Repo được phát hiện tại:

```text
D:\Business\AutoGenVid\create-video-news-tl\OmniVoice-Studio
```

Dữ liệu và model:

```text
D:\Business\AutoGenVid\OmniVoiceData
D:\Business\AutoGenVid\.cache\huggingface\hub
```

Nghe thử thật:

```powershell
.\.venv\Scripts\python.exe scripts\check_omnivoice_samples.py
```

Không dùng giọng người nổi tiếng hoặc người không cho phép. Có thể thêm reference voice hợp pháp trong OmniVoice Studio; profile sẽ tự xuất hiện trong danh sách app.

## Test

```powershell
.\scripts\run_tests.ps1
.\.venv\Scripts\python.exe scripts\run_e2e_fixture.py
```

Xem thêm [cài Windows](docs/INSTALL_WINDOWS.md), [kiến trúc](docs/ARCHITECTURE.md), [OmniVoice](docs/OMNIVOICE_SETUP.md), [license media](docs/MEDIA_LICENSE.md) và [sửa lỗi](docs/TROUBLESHOOTING.md).
