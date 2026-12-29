# Roadmap

## v0.1 — reliable handoff and review gate
- Date-specific brief import (no yesterday fallback)
- Real image upload and signature/dimension validation
- Deterministic WP-YYYYMMDD-NNN identifiers
- Missing asset report
- Manual review state stored in SQLite
- Per-platform drafts attached to real assets
- Publishing hard-disabled

## v0.2 — local image generation
- ComfyUI API workflow adapter
- Poll prompt history until output files exist
- Verify returned output paths and persist generated files
- Retry/backoff and idempotency keys

## v0.3 — scheduled production
- APScheduler/worker with Asia/Shanghai timezone
- Daily run ledger and stage-level failure reasons
- Human review notification with links to exact image files
- No silent success; each task reports real artifact counts

## v0.4 — platform scheduling
- Evaluate Postiz API/OAuth support per target platform
- Enable only officially supported integrations after account authorization
- Require explicit human approval before creating scheduled posts
- Never bypass login, CAPTCHA, platform controls or rate limits

## Known limitation
A hosted static Site cannot itself run a persistent Python worker or safely store uploaded originals. Deploy this API/worker on a persistent host with a mounted volume or object storage. The existing Sites front-end can become the dashboard client.
