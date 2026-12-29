# Lao Song AI Wallpaper Line

A self-hosted, approval-first wallpaper production pipeline. This repository contains an original orchestration service; it does not copy or redistribute third-party application source.

## Why this exists
The previous prototype had three operational gaps: generated images were not reliably handed off to packaging, local browser storage was mistaken for durable workflow storage, and scheduled tasks could report progress without verifying real image files. This service makes each stage explicit and verifies assets before review.

## Pipeline
1. Research brief: import a date-specific JSON brief. The service validates the date and allowed style.
2. Generate: optionally call a locally hosted ComfyUI API workflow. If ComfyUI/workflow is not configured, generation is reported as blocked (never simulated).
3. Ingest: upload the actual PNG/JPEG/WebP files. The server checks file signature, dimensions, aspect ratio, filename and date-coded ID.
4. Preflight: inspect real dimensions, file size, alpha channel and basic image metadata. This is a technical preflight, not a copyright determination.
5. Package: save per-platform copy drafts (Xiaohongshu, Douyin, Kuaishou, WeChat Channels) against the exact asset.
6. Human review: only an uploaded asset can be approved or rejected.
7. Publish: intentionally disabled in this first release. No post is sent and no external draft is created.

## Run locally
```bash
cp .env.example .env
docker compose up --build
```
Open http://localhost:8000/docs

## Required setup
- Python 3.12+
- Docker Compose (recommended)
- Optional: ComfyUI running on a machine reachable from the API container, plus a valid API workflow JSON.
- No paid image API is called by this project.

## API quick start
- `GET /health`
- `POST /briefs/import` with the date-specific JSON
- `POST /batches/{date}/assets` multipart upload; expected IDs: `WP-YYYYMMDD-001` through `003`
- `GET /batches/{date}/preflight`
- `POST /assets/{asset_id}/review` with `{"decision":"approved"}` or `{"decision":"rejected","note":"..."}`
- `GET /batches/{date}`

## Safety defaults
- Publishing is hard-disabled by default.
- No browser automation, CAPTCHA bypass, scraping behind login, or credential collection.
- The review endpoint rejects assets that do not exist on disk.
- The service never reports an image as generated unless an actual file was uploaded or returned by the configured ComfyUI instance.
- Keep API credentials in environment variables; never commit real tokens.

## Open-source components considered
- [ComfyUI](https://github.com/Comfy-Org/ComfyUI) (GPL-3.0): optional local image-generation engine via its API. Install and comply with its license separately.
- [Postiz](https://github.com/gitroomhq/postiz-app) (AGPL-3.0): optional future scheduling integration through its supported API/OAuth flows. It is not bundled here.
- [n8n](https://github.com/n8n-io/n8n) (Sustainable Use License): optional orchestration layer; not bundled here.

This repository's orchestration code is provided under MIT; see LICENSE.
