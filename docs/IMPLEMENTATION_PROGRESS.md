# Implementation Progress

## Milestone 0 — Complete

- [x] Existing working state committed as `4d4516f`.
- [x] Environment audited.
- [x] Current architecture documented.
- [x] Layered configuration and D-drive storage policy added.
- [x] Ollama and OmniVoice discovery module added.
- [x] Windows setup, environment check, start and test scripts added.
- [x] Milestone 0 tests: `3 passed`.
- [x] Environment checker completed; app smoke endpoint returned HTTP 200.

## Milestone 1 — Complete

- [x] Article extraction with Trafilatura, DOM fallback and optional Playwright fallback.
- [x] Canonical metadata, article media, warnings and raw HTML persistence.
- [x] Structured fact schema, local Ollama extraction and deterministic offline fallback.
- [x] Fact verification preserving attributed/qualified claims.
- [x] Duration-aware scripts; every factual sentence carries one or more fact IDs.
- [x] Sentence audit and up to two automatic repair rounds; unsupported scripts cannot render.
- [x] Safe SQLite migrations and persisted project/article/fact/script state.
- [x] SSRF guard for URLs received by the new project pipeline.
- [x] Source, Facts and Script tabs added to the existing UI without removing the legacy preview flow.
- [x] Milestone 1 tests: `8 passed`.
- [x] Flask smoke checks: `/` and `/api/projects` HTTP 200; private URL rejected HTTP 400.

## Milestone 2 — Complete

- [x] Separate display text and TTS speech text for Vietnamese and English.
- [x] Normalize common football currencies, scores, seasons, percentages and numbers.
- [x] Bundled pronunciation dictionaries plus persistent user overrides and UI editor.
- [x] Scene planning with 3–6.5 second bounds, fact IDs, entities and focused search queries.
- [x] Fact-backed news overlay labels/headlines and explicit forbidden visuals.
- [x] Subtitle chunks and scene-based preliminary timing.
- [x] Basic Storyboard tab with scene timing, speech, subtitle, overlay and search intent.
- [x] Milestone 2 tests: `12 passed` total.
- [x] Flask and pronunciation endpoint smoke checks returned HTTP 200.

## Milestone 3 — Complete

- [x] Provider interface with article media, Wikimedia, Openverse, official-site, web and local-upload boundaries.
- [x] Free-provider timeouts and structured source/license metadata.
- [x] Entity/context scoring; unknown licenses and missing main entities are penalized.
- [x] Auto-safe threshold: uncertain images cannot be silently approved.
- [x] 1080×1920 fact-backed graphic fallback with visible source attribution.
- [x] Safe bounded image downloader with redirect URL validation and MIME/size checks.
- [x] Storyboard media preview includes score, source, license, Search again and Upload controls.
- [x] Uploaded image/video validation and manual selection persistence.
- [x] Milestone 3 tests: `16 passed` total.

## Milestone 4 — Complete

- [x] Read and integrated OmniVoice Studio's real FastAPI `/generate` entrypoint.
- [x] Backend auto-start uses the D-drive repo, data, Hugging Face cache and temp directories.
- [x] Fixed backend working directory and Hugging Face hub cache resolution.
- [x] One fixed profile ID and deterministic seed are used for every scene in a project.
- [x] Scene audio cache is keyed by speech text, voice, language, seed and adapter version.
- [x] Empty/malformed audio is detected with ffprobe; generation retries with actionable errors.
- [x] FFmpeg silence trim, high-pass, compression, loudness normalization and limiter.
- [x] Scene timings update from actual audio duration; subtitle cues and ASS are rebuilt afterward.
- [x] OmniVoice profiles appear before Edge voices; storyboard has one-click full-project voice generation.
- [x] App-related C-drive caches/data (about 15.09 GB) moved to D with compatibility junctions.
- [x] Milestone 4 tests: `19 passed` total.
- [x] Real RTX 3060 smoke: health CUDA OK; Vietnamese WAV 1.290 s; English WAV 2.554 s; 24 kHz mono.

## Milestone 5 — Complete

- [x] Modular timeline builder, FFmpeg renderer and ffprobe validator.
- [x] Per-scene local approved media and per-scene OmniVoice audio are mandatory.
- [x] 1080×1920, 30 fps, H.264, AAC, yuv420p and faststart output.
- [x] RTX/NVENC auto-detection with `libx264` fallback.
- [x] Four deterministic pan/zoom variants, short fades and restrained overlays.
- [x] Locally synthesized copyright-free swoosh/ting effects mixed below narration.
- [x] ASS subtitles burned after the scene timeline is assembled.
- [x] Background render jobs persist progress, commands, output and validation in SQLite.
- [x] Final Check UI blocks render for audit/media/voice/subtitle failures.
- [x] Milestone 5 tests: `20 passed` total.
- [x] FFmpeg smoke render passed with 1080×1920 video and AAC audio.

## Milestone 6 — Complete

- [x] Required Windows, architecture, troubleshooting, OmniVoice and media-license docs.
- [x] README rewritten with exact setup/start/test/model/voice/render commands.
- [x] Repeated-article persistence migration fixed with composite fact primary key and legacy backup.
- [x] Invalid upload, SSRF, Ollama health and OmniVoice health coverage.
- [x] App-related Hugging Face/OmniVoice data (~15.09 GB) moved from C to D with junctions.
- [x] Ollama model data (~8.95 GB on disk) moved from C to D with a compatibility junction.
- [x] Full automated suite: `23 passed`.
- [x] Local fixture E2E: article → facts → script → 6 scenes → graphics → mock consistent voice → ASS → MP4.
- [x] E2E output: H.264 1080×1920 + AAC 48 kHz, 29.933 seconds, encoded with `h264_nvenc`.
- [x] Flask app HTTP 200; OmniVoice health CUDA/RTX 3060; Ollama model remained available after migration.

Browser-plugin visual automation could not attach its local webview. UI correctness was still checked by
JavaScript syntax, Flask/API smoke tests and the rendered E2E frame; the app is live for manual inspection.
