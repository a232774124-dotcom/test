# ComfyUI workflow slot

Place a ComfyUI API-format workflow JSON here as `wallpaper_api.json` and configure `COMFYUI_URL`.

The workflow must expose prompt/seed/size inputs and save generated images to a mounted output directory or return a verifiable history/output path. This repository deliberately does not ship model weights or claim generation works without a configured ComfyUI server and model. See https://github.com/Comfy-Org/ComfyUI.
