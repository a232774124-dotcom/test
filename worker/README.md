# Windows local-GPU worker

This design keeps the API, database and original files in the cloud while using the user's existing Windows GPU for actual image generation. The worker makes outbound HTTPS calls only; no inbound port or public exposure of the Windows PC is required.

## One-time setup

1. Install Python 3.11+ and ComfyUI on the Windows PC.
2. Start ComfyUI and confirm it is reachable at `http://127.0.0.1:8188`.
3. Export a workflow using **Save (API Format)** and save it as `workflows/wallpaper_api.json`.
4. Ensure the workflow uses the five placeholders documented in `workflows/README.md`.
5. Deploy the backend with a persistent volume mounted at `/data`, set `ENVIRONMENT=production` and a strong `API_TOKEN`.
6. In PowerShell, set the environment variables for the current session:

```powershell
$env:WALLPAPER_API_URL = "https://YOUR-DEPLOYED-API"
$env:WALLPAPER_API_TOKEN = "YOUR_API_TOKEN"
$env:COMFYUI_URL = "http://127.0.0.1:8188"
$env:COMFYUI_WORKFLOW_PATH = "workflows/wallpaper_api.json"
```

7. Run `worker/start_worker.ps1`. Keep the PC awake while jobs are being processed.

## Daily flow

The dashboard/backend queues three date-scoped generation jobs at `POST /api/cloud/{date}/generation-jobs`. The worker polls `GET /api/worker/jobs/next`, runs ComfyUI, and sends the actual PNG bytes to `POST /api/worker/jobs/{job_id}/complete`. The API validates PNG decoding, 9:16 aspect ratio, minimum height, SHA-256 and duplicate IDs before saving to persistent cloud storage.

The worker retries failed jobs once. Job leases expire after five minutes so a disconnected worker does not hold a job forever.

## Important

- This uses the Windows GPU and avoids renting a cloud GPU, but the PC and ComfyUI must be running.
- The API token must never be committed to Git or placed in the dashboard's browser JavaScript.
- Generation jobs do not create images until a real worker claims them.
- Publishing to Douyin/Xiaohongshu remains disabled.
