# Current Architecture Audit

## Snapshot

- Backend: Python 3.12 + Flask.
- Frontend: static HTML, CSS and vanilla JavaScript.
- Entrypoint: `app.py`; Windows launchers are `run_app.bat` and `scripts/start_app.ps1`.
- Persistence: in-memory `jobs` dictionary plus `.work/` and `outputs/`; no database before this migration.
- Article extraction: `requests` + BeautifulSoup with duplicated extractor implementations in `app.py`.
- Ollama: installed and running, but the legacy app does not call it.
- Voice: Edge Neural TTS plus a local helper that imports VoxCPM2/KittenTTS from OmniVoice's venv.
- Media: article images, Bing/Google HTML parsing, Wikipedia/Wikimedia, relevance heuristics and graphic fallback.
- Render: Pillow frame generation piped to FFmpeg; H.264 NVENC is preferred, AAC audio is muxed with local sound effects.

## Environment

- Project root: `D:\Business\AutoGenVid\create-video-news-tl`.
- Python venv: project-local on D.
- OmniVoice: `D:\Business\AutoGenVid\create-video-news-tl\OmniVoice-Studio`.
- GPU: NVIDIA GeForce RTX 3060 12 GB; CUDA and NVENC available.
- Ollama: 0.32.1, model `gemma4:e4b` (completion + vision + audio + tools).
- FFmpeg/FFprobe: 8.1.1.

## Current Problems

1. `app.py` contains many duplicate function definitions; only the final definition is active.
2. Jobs and storyboard state disappear when the process exits.
3. Article data, facts, scripts, scenes, media scores, TTS segments and subtitle cues are not normalized.
4. Ollama is not integrated for structured fact/script generation or audits.
5. Media license and source metadata are incomplete.
6. Subtitle text is burned as a frame caption rather than generated as an auditable ASS timeline.
7. Network input validation is insufficient for a URL-processing application.
8. Tests and local fixtures are missing.

## Reusable Modules

- Flask UI and asynchronous job polling.
- Article HTML heuristics as extraction fallback.
- Image download/deduplication and NVENC render path.
- Existing graphic card/frame renderer.
- Edge TTS retry logic and OmniVoice helper.
- Save/download workflow and local-only host binding.

## Refactor Targets

- Extract configuration, discovery, schemas, database and services into `article_video/`.
- Route all project state through SQLite and project directories.
- Keep `app.py` as a compatibility/web adapter while moving domain behavior into services.
- Replace unstructured scene dictionaries at persistence boundaries with validated models.
- Introduce provider interfaces, media scoring, safe URL validation and graphic fallback decisions.
- Add exact ASS subtitle timelines from per-scene audio durations.

## New Modules

- `article_video/config.py`, `discovery.py`, `database.py`, `models.py`.
- `article_video/services/` for extraction, facts, scripts, speech, scenes, media, TTS, subtitles and render.
- `article_video/schemas/` for validated structured payloads.
- `tests/fixtures/` and offline end-to-end tests.

## Dependencies

- PyYAML for layered configuration.
- Trafilatura for primary article extraction.
- Pydantic for Ollama structured outputs and service boundaries.
- httpx for bounded local/API calls.
- pytest for regression and end-to-end tests.

## Migration Plan

1. Preserve the existing working tree in Git.
2. Add central configuration and system discovery with all caches on D.
3. Add SQLite migrations and normalized project data models.
4. Add extraction/fact/script services and store all intermediate artifacts.
5. Add speech/scene/subtitle services and storyboard APIs.
6. Add safe media providers/ranking/fallback and manual replacement.
7. Add OmniVoice adapter, ASS rendering, FFmpeg validation and an offline E2E test.
8. Keep legacy preview rendering operational throughout the migration.
