# Kiến trúc

```text
Flask UI/API
  ├─ ProjectPipeline
  │   ├─ article extraction
  │   ├─ facts → verification
  │   ├─ duration script → audit/repair
  │   └─ scene/subtitle plan
  ├─ MediaPipeline
  │   ├─ article/Wikimedia/Openverse/providers
  │   ├─ semantic + metadata score
  │   └─ verified-fact graphic fallback
  ├─ OmniVoiceService
  │   ├─ D-drive FastAPI backend
  │   ├─ fixed profile + seed, per-scene cache
  │   └─ FFmpeg audio post-process
  ├─ FFmpegRenderer
  │   ├─ approved local media + scene audio
  │   ├─ overlay, animation, local SFX, ASS
  │   └─ NVENC → ffprobe validation
  └─ SQLite
      └─ full persistent project state
```

`app.py` vẫn giữ legacy preview để không phá workflow cũ. Mọi tính năng mới nằm trong `article_video/` và dùng API `/api/projects/...`.

Các log có cấu trúc nằm tại `projects/{project_id}/logs`; lệnh FFmpeg và log render nằm dưới `render_work/{job_id}/logs`.

## Nguyên tắc an toàn

- Bài báo là dữ liệu không tin cậy trong prompt.
- URL public được kiểm tra DNS/IP để chặn SSRF.
- Upload bị giới hạn extension, kích thước và nội dung.
- Subprocess luôn dùng argument list.
- Media không đủ điểm dùng graphic thay vì ảnh sai.
- Render bị chặn nếu audit/media/voice/subtitle thiếu.
