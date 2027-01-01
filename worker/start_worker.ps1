$ErrorActionPreference = "Stop"
if (-not $env:WALLPAPER_API_URL) { throw "Set WALLPAPER_API_URL to your deployed HTTPS API base URL." }
if (-not $env:WALLPAPER_API_TOKEN) { throw "Set WALLPAPER_API_TOKEN in this PowerShell session; do not save it in this file." }
if (-not $env:COMFYUI_URL) { $env:COMFYUI_URL = "http://127.0.0.1:8188" }
if (-not $env:COMFYUI_WORKFLOW_PATH) { $env:COMFYUI_WORKFLOW_PATH = "workflows/wallpaper_api.json" }
py -m pip install -r worker/requirements.txt
py worker/run_worker.py
