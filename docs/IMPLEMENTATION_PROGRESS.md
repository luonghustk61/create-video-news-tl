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

## Milestones 4–6

Pending implementation and validation.
