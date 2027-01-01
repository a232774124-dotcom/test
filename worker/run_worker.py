"""Windows GPU worker for a local ComfyUI instance.

Run ComfyUI locally, configure the environment variables below, then run:
    py -m pip install -r worker/requirements.txt
    py worker/run_worker.py

The worker only makes outbound HTTPS requests to the configured private API.
"""
from __future__ import annotations
import json
import os
import socket
import time
from pathlib import Path

import requests

API_BASE_URL = os.environ["WALLPAPER_API_URL"].rstrip("/")
API_TOKEN = os.environ["WALLPAPER_API_TOKEN"]
COMFYUI_URL = os.getenv("COMFYUI_URL", "http://127.0.0.1:8188").rstrip("/")
WORKFLOW_PATH = Path(os.getenv("COMFYUI_WORKFLOW_PATH", "workflows/wallpaper_api.json"))
WORKER_ID = os.getenv("WALLPAPER_WORKER_ID", socket.gethostname())
POLL_SECONDS = int(os.getenv("WALLPAPER_POLL_SECONDS", "5"))
TIMEOUT_SECONDS = int(os.getenv("COMFYUI_TIMEOUT_SECONDS", "240"))

SESSION = requests.Session()
SESSION.headers.update({"Authorization": f"Bearer {API_TOKEN}", "X-Worker-Id": WORKER_ID})


def substitute(value, mapping):
    if isinstance(value, dict):
        return {k: substitute(v, mapping) for k, v in value.items()}
    if isinstance(value, list):
        return [substitute(v, mapping) for v in value]
    if isinstance(value, str):
        for key, replacement in mapping.items():
            value = value.replace("{{" + key + "}}", str(replacement))
    return value


def generate(job):
    workflow = json.loads(WORKFLOW_PATH.read_text(encoding="utf-8"))
    mapping = {
        "POSITIVE_PROMPT": job["positive_prompt"],
        "NEGATIVE_PROMPT": job["negative_prompt"],
        "WIDTH": job["width"],
        "HEIGHT": job["height"],
        "SEED": job["seed"],
    }
    prompt = substitute(workflow, mapping)
    queued = requests.post(f"{COMFYUI_URL}/prompt", json={"prompt": prompt}, timeout=30)
    queued.raise_for_status()
    prompt_id = queued.json().get("prompt_id")
    if not prompt_id:
        raise RuntimeError("ComfyUI did not return prompt_id")

    deadline = time.time() + TIMEOUT_SECONDS
    while time.time() < deadline:
        time.sleep(2)
        history = requests.get(f"{COMFYUI_URL}/history/{prompt_id}", timeout=20)
        history.raise_for_status()
        record = history.json().get(prompt_id, {})
        outputs = record.get("outputs", {})
        images = [img for output in outputs.values() for img in output.get("images", [])]
        if images:
            image = images[0]
            result = requests.get(
                f"{COMFYUI_URL}/view",
                params={"filename": image["filename"],
                        "subfolder": image.get("subfolder", ""),
                        "type": image.get("type", "output")},
                timeout=60,
            )
            result.raise_for_status()
            return result.content
        if record.get("status", {}).get("status_str") == "error":
            raise RuntimeError("ComfyUI reported a generation error")
    raise TimeoutError(f"ComfyUI timed out after {TIMEOUT_SECONDS}s")


def main():
    if not WORKFLOW_PATH.is_file():
        raise SystemExit(f"Workflow file not found: {WORKFLOW_PATH}")
    print(f"Wallpaper worker {WORKER_ID} connected to {API_BASE_URL}")
    while True:
        try:
            response = SESSION.get(f"{API_BASE_URL}/api/worker/jobs/next", timeout=30)
            response.raise_for_status()
            job = response.json().get("job")
            if not job:
                time.sleep(POLL_SECONDS)
                continue
            print(f"Processing {job['asset_id']} (attempt {job['attempt']})")
            try:
                image_bytes = generate(job)
                completed = SESSION.post(
                    f"{API_BASE_URL}/api/worker/jobs/{job['job_id']}/complete",
                    data=image_bytes,
                    headers={"Content-Type": "image/png"},
                    timeout=90,
                )
                completed.raise_for_status()
                print(f"Saved {job['asset_id']} SHA256={completed.json().get('sha256')}")
            except Exception as exc:
                try:
                    SESSION.post(
                        f"{API_BASE_URL}/api/worker/jobs/{job['job_id']}/fail",
                        json={"error": str(exc)},
                        timeout=30,
                    ).raise_for_status()
                except Exception:
                    pass
                print(f"Job failed: {job['asset_id']}: {exc}")
        except requests.RequestException as exc:
            print(f"API unavailable: {exc}")
            time.sleep(max(POLL_SECONDS, 10))


if __name__ == "__main__":
    main()
