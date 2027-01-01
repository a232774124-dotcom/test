# ComfyUI API workflow slot

Place a ComfyUI API-format workflow JSON here as `wallpaper_api.json`.

The Windows worker substitutes these exact placeholders in string values:
- `{{POSITIVE_PROMPT}}`
- `{{NEGATIVE_PROMPT}}`
- `{{WIDTH}}`
- `{{HEIGHT}}`
- `{{SEED}}`

The workflow must be exported from ComfyUI using **Save (API Format)**, and must output at least one PNG image in the ComfyUI history response. Do not use the normal UI workflow export.

The repository does not ship model weights or a universal workflow because node packs and checkpoint names vary by installation. Configure the workflow for the models and custom nodes installed on your Windows GPU machine. The worker will fail a job visibly if the workflow or ComfyUI is unavailable; it never substitutes a generated-looking placeholder.

See `worker/README.md` for the Windows worker setup.
