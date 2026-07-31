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

## Milestones 2–6

Pending implementation and validation.
