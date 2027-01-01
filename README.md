# AI Wallpaper Line

Approval-first backend for the existing AI wallpaper dashboard. The service is designed to replace unreliable browser-local handoffs with date-scoped persistent storage and verifiable file metadata.

## What is implemented in v0.2

- Date-scoped brief import; no fallback to yesterday.
- Sites-compatible API under `/api/cloud/{date}`.
- Optional cloud job queue for a Windows GPU worker running local ComfyUI; jobs are leased, retried once and completed only by uploading real PNG bytes.
- Original image upload as raw PNG bytes with strict date/ID checks, Pillow decode, 9:16 tolerance, minimum 1080px height, byte count and SHA-256.
- Idempotency: identical bytes for an existing ID are accepted as already present; different bytes return 409 and never overwrite.
- Persistent original and cover storage under `APP_DATA_DIR`, with SQLite metadata and checksum verification on reads.
- Separate 1080x1440 preview covers that preserve the source original and record its SHA-256.
- Four platform drafts per asset (小红书、抖音、快手、微信视频号), keyed by asset and platform.
- Human review endpoint; approval is blocked until a matching cover and all four drafts exist.
- Publishing is disabled. No platform posts or external drafts are sent.

## Run locally

```bash
cp .env.example .env
# Set a long random API_TOKEN before exposing this service.
docker compose up --build -d
```

Open `http://localhost:8000/docs`. In production use HTTPS, set `ENVIRONMENT=production`, set `API_TOKEN`, and attach a persistent disk/volume to `/data`. A container filesystem without a persistent volume is not durable.

## Sites API contract

- `GET /api/cloud/batches` — lists the latest eight dated batches.
- `GET /api/cloud/{date}` — returns brief, verified assets/covers, drafts, missing items, generation jobs, ready flag and human review states.
- `POST /api/cloud/{date}/generation-jobs` — queue exactly three date-matched prompts for the Windows GPU worker.
- `GET /api/worker/jobs/next` — lease the next generation job to a worker.
- `POST /api/worker/jobs/{job_id}/complete` / `fail` — upload actual PNG bytes or report a real generation failure.
- `PUT /api/cloud/{date}/brief` — import today's JSON brief.
- `PUT /api/cloud/{date}/{asset_id}/image` — raw PNG bytes; headers `X-Image-Origin: imagegen`, `X-Image-Name`, `X-Image-Prompt`, `X-Library-Id`.
- `PUT /api/cloud/{date}/{asset_id}/cover` — raw 1080x1440 PNG; header `X-Asset-Sha` must equal original SHA-256.
- `POST /api/cloud/{date}/{asset_id}/cover/generate?title=...` — creates a separate preview cover from an existing original.
- `PUT /api/cloud/{date}/{asset_id}/package` — JSON `{assetSha,drafts:[{platform,title,body,tags,time}]}` with exactly four platforms and 12:00/20:00 suggestion times.
- `POST /api/cloud/{date}/{asset_id}/review` — explicit human decision only.
- `GET /api/cloud/{date}/publish` — read-only queue; publishing remains disabled.

Send `Authorization: Bearer <API_TOKEN>`, `OAI-Sites-Authorization: Bearer <API_TOKEN>`, or `X-API-Key: <API_TOKEN>`. Never put tokens in URLs, frontend code, Git, task prompts or browser scripts. The Sites frontend must call this API through a server-side adapter; do not expose the service token to the browser.

## Important deployment blockers

1. The existing Sites project is a frontend and cannot host a persistent Python worker or durable file volume. This backend must be deployed separately and the Sites server-side adapter must be connected to it.
2. Real AI generation is not yet wired to a live GPU. A reachable ComfyUI API server, model and API-format workflow are still required. No fake images are generated when that dependency is missing.
3. Publishing to Douyin/Xiaohongshu is intentionally disabled until official app permissions, OAuth, self-only visibility and result reconciliation are implemented and tested.
4. The current version supplies the reliable ingest/package/review API, not an assertion that the production deployment is live.

## Tests

```bash
pip install -r requirements.txt
PYTHONPATH=. pytest -q
```
