from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import sqlite3
import uuid
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile, Request
from pydantic import BaseModel, Field
from PIL import Image, UnidentifiedImageError

DATA_DIR = Path(os.getenv("APP_DATA_DIR", "/data"))
ASSET_DIR = DATA_DIR / "assets"
COVER_DIR = DATA_DIR / "covers"
MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_BYTES", str(25 * 1024 * 1024)))
API_TOKEN = os.getenv("API_TOKEN", "").strip()
ENVIRONMENT = os.getenv("ENVIRONMENT", "development").lower()
TIMEZONE = ZoneInfo(os.getenv("TIMEZONE", "Asia/Shanghai"))
DB_PATH = DATA_DIR / "wallpaper.sqlite3"
ASSET_DIR.mkdir(parents=True, exist_ok=True)
COVER_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_STYLES = {"极简柔光", "东方山水", "梦幻极光", "抽象流体", "几何光影", "星空幻境"}
PLATFORMS = {"小红书", "抖音", "快手", "微信视频号"}
EXPECTED_IDS = {f"WP-{d:%Y%m%d}-{i:03d}" for d in [date.today()] for i in range(1, 4)}

app = FastAPI(title="AI Wallpaper Line", version="0.2.0",
              description="Approval-first wallpaper production API. Publishing is disabled.")

def now_local():
    return datetime.now(TIMEZONE)


def require_api_access(request: Request):
    if not API_TOKEN:
        if ENVIRONMENT == "production":
            raise HTTPException(503, "API_TOKEN must be configured in production")
        return
    auth = request.headers.get("authorization", "") or request.headers.get("oai-sites-authorization", "")
    supplied = auth[7:].strip() if auth.lower().startswith("bearer ") else (auth or request.headers.get("x-api-key", ""))
    if not supplied or not hmac.compare_digest(supplied, API_TOKEN):
        raise HTTPException(401, "API authorization required")


def db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    with db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS briefs(
          day TEXT PRIMARY KEY, topic TEXT NOT NULL, style TEXT NOT NULL,
          brief TEXT NOT NULL, source TEXT NOT NULL, raw_json TEXT NOT NULL,
          created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS assets(
          asset_id TEXT PRIMARY KEY, day TEXT NOT NULL, filename TEXT NOT NULL,
          path TEXT NOT NULL, width INTEGER NOT NULL, height INTEGER NOT NULL,
          bytes INTEGER NOT NULL, format TEXT NOT NULL, preflight TEXT NOT NULL,
          review_status TEXT NOT NULL DEFAULT 'pending', review_note TEXT NOT NULL DEFAULT '',
          created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS drafts(
          id TEXT PRIMARY KEY, asset_id TEXT NOT NULL, platform TEXT NOT NULL,
          title TEXT NOT NULL, body TEXT NOT NULL, hashtags TEXT NOT NULL,
          suggested_time TEXT NOT NULL,
          FOREIGN KEY(asset_id) REFERENCES assets(asset_id)
        );
        """)
init_db()

class Brief(BaseModel):
    date: date
    topic: str = Field(min_length=2, max_length=200)
    style: str
    brief: str = Field(min_length=5)
    source: str = ""

class Review(BaseModel):
    decision: str
    note: str = ""

class Draft(BaseModel):
    platform: str
    title: str
    body: str
    hashtags: str = ""
    suggested_time: str = "20:00"

@app.get("/health")
def health():
    return {"ok": True, "version": app.version, "publishing_enabled": False,
            "data_dir": str(DATA_DIR)}

@app.post("/briefs/import", dependencies=[Depends(require_api_access)])
def import_brief(payload: Brief):
    if payload.style not in ALLOWED_STYLES:
        raise HTTPException(422, "style is not in the approved style list")
    raw = payload.model_dump(mode="json")
    with db() as con:
        con.execute("""INSERT OR REPLACE INTO briefs VALUES(?,?,?,?,?,?,?)""",
          (payload.date.isoformat(), payload.topic, payload.style, payload.brief,
           payload.source, json.dumps(raw, ensure_ascii=False), datetime.now(timezone.utc).isoformat()))
    return {"status": "imported", "date": payload.date.isoformat(), "topic": payload.topic}

@app.get("/briefs/{day}", dependencies=[Depends(require_api_access)])
def get_brief(day: date):
    with db() as con:
        row = con.execute("SELECT * FROM briefs WHERE day=?", (day.isoformat(),)).fetchone()
    if not row:
        raise HTTPException(404, "No brief for this date; do not reuse yesterday's brief.")
    return dict(row)

@app.post("/batches/{day}/assets", dependencies=[Depends(require_api_access)])
async def upload_asset(day: date, file: UploadFile = File(...), asset_id: str = ""):
    expected = {f"WP-{day:%Y%m%d}-{i:03d}" for i in range(1, 4)}
    if asset_id not in expected:
        raise HTTPException(422, f"asset_id must be one of {sorted(expected)}")
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in {".png", ".jpg", ".jpeg", ".webp"}:
        raise HTTPException(415, "Only PNG, JPEG and WebP files are accepted")
    target = ASSET_DIR / f"{asset_id}{suffix}"
    content = await file.read()
    if len(content) > 25 * 1024 * 1024:
        raise HTTPException(413, "File exceeds 25 MB")
    target.write_bytes(content)
    try:
        with Image.open(target) as im:
            im.verify()
        with Image.open(target) as im:
            width, height = im.size
            fmt = im.format or suffix[1:].upper()
            ratio = width / height
            checks = {
                "valid_image": True,
                "portrait": height > width,
                "near_9_16": abs(ratio - 9/16) <= 0.035,
                "minimum_1080px_height": height >= 1080,
                "format": fmt,
                "copyright_review": "manual_required",
                "visual_quality_review": "manual_required"
            }
    except (UnidentifiedImageError, OSError):
        target.unlink(missing_ok=True)
        raise HTTPException(422, "Uploaded file is not a readable image")
    with db() as con:
        con.execute("""INSERT OR REPLACE INTO assets
        (asset_id,day,filename,path,width,height,bytes,format,preflight,review_status,review_note,created_at)
        VALUES(?,?,?,?,?,?,?,?,?,'pending','',?)""",
        (asset_id, day.isoformat(), file.filename or target.name, str(target),
         width, height, len(content), fmt, json.dumps(checks), datetime.now(timezone.utc).isoformat()))
    return {"asset_id": asset_id, "day": day.isoformat(), "width": width, "height": height,
            "bytes": len(content), "format": fmt, "preflight": checks,
            "review_status": "pending"}

@app.get("/batches/{day}/preflight", dependencies=[Depends(require_api_access)])
def preflight(day: date):
    with db() as con:
        rows = con.execute("SELECT * FROM assets WHERE day=? ORDER BY asset_id", (day.isoformat(),)).fetchall()
    expected = [f"WP-{day:%Y%m%d}-{i:03d}" for i in range(1,4)]
    found = {r["asset_id"] for r in rows}
    return {"day": day.isoformat(), "expected": expected,
            "missing": [x for x in expected if x not in found],
            "assets": [{**dict(r), "path": Path(r["path"]).name,
                        "preflight": json.loads(r["preflight"])} for r in rows],
            "ready_for_human_review": len(found) == 3}

@app.post("/assets/{asset_id}/review", dependencies=[Depends(require_api_access)])
def review(asset_id: str, payload: Review):
    if payload.decision not in {"approved", "rejected"}:
        raise HTTPException(422, "decision must be approved or rejected")
    with db() as con:
        row = con.execute("SELECT * FROM assets WHERE asset_id=?", (asset_id,)).fetchone()
        if not row or not Path(row["path"]).is_file():
            raise HTTPException(404, "A real uploaded image is required before review")
        con.execute("UPDATE assets SET review_status=?, review_note=? WHERE asset_id=?",
                    (payload.decision, payload.note, asset_id))
    return {"asset_id": asset_id, "review_status": payload.decision}

@app.post("/assets/{asset_id}/drafts", dependencies=[Depends(require_api_access)])
def add_draft(asset_id: str, payload: Draft):
    if payload.platform not in PLATFORMS:
        raise HTTPException(422, "Unsupported platform")
    with db() as con:
        row = con.execute("SELECT asset_id FROM assets WHERE asset_id=?", (asset_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Asset not found")
        draft_id = str(uuid.uuid4())
        con.execute("INSERT INTO drafts VALUES(?,?,?,?,?,?,?)",
          (draft_id, asset_id, payload.platform, payload.title, payload.body,
           payload.hashtags, payload.suggested_time))
    return {"draft_id": draft_id, "asset_id": asset_id, "platform": payload.platform,
            "status": "draft_only", "published": False}

@app.get("/batches/{day}", dependencies=[Depends(require_api_access)])
def get_batch(day: date):
    with db() as con:
        brief = con.execute("SELECT day,topic,style FROM briefs WHERE day=?", (day.isoformat(),)).fetchone()
        assets = con.execute("SELECT asset_id,filename,width,height,bytes,review_status,review_note FROM assets WHERE day=? ORDER BY asset_id", (day.isoformat(),)).fetchall()
        drafts = con.execute("""SELECT d.* FROM drafts d JOIN assets a ON a.asset_id=d.asset_id
                                WHERE a.day=? ORDER BY d.asset_id,d.platform""", (day.isoformat(),)).fetchall()
    return {"date": day.isoformat(), "brief": dict(brief) if brief else None,
            "assets": [dict(x) for x in assets], "drafts": [dict(x) for x in drafts],
            "publishing": {"enabled": False, "reason": "Publishing is intentionally disabled in v0.1"}}

@app.post("/publish/{asset_id}", dependencies=[Depends(require_api_access)])
def publish_blocked(asset_id: str):
    raise HTTPException(423, "Publishing is disabled. Human review and official platform authorization are required.")


# Sites dashboard compatibility routes: durable uploads, checksums, covers, packages and human review.
from app.reliability import attach_routes  # noqa: E402
attach_routes(app)
