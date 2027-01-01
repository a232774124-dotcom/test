from datetime import date
import os
import tempfile
from io import BytesIO
from PIL import Image

os.environ["APP_DATA_DIR"] = tempfile.mkdtemp(prefix="wallpaper-line-test-")
from fastapi.testclient import TestClient
from app.main import app, ALLOWED_STYLES

client = TestClient(app)

def png_bytes(size=(1080, 1920), color=(20, 40, 60)):
    buf = BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()

def test_health_reports_publish_disabled():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["publishing_enabled"] is False

def test_expected_ids_are_date_scoped():
    assert [f"WP-{date(2027, 1, 1):%Y%m%d}-{n:03d}" for n in range(1, 4)] == [
        "WP-20270101-001", "WP-20270101-002", "WP-20270101-003"
    ]

def test_batch_reports_all_missing_without_fabricating_assets():
    r = client.get("/batches/2027-01-01/preflight")
    assert r.status_code == 200
    data = r.json()
    assert data["ready_for_human_review"] is False
    assert len(data["missing"]) == 3
    assert len(data["assets"]) == 0

def test_brief_style_allowlist_is_small_and_explicit():
    assert "东方山水" in ALLOWED_STYLES
    assert len(ALLOWED_STYLES) == 6

def test_sites_cloud_api_full_storage_review_path_without_publishing():
    day = "2027-01-02"
    brief = client.put(f"/api/cloud/{day}/brief", json={
        "date": day, "topic": "Test topic", "style": "东方山水",
        "brief": "Test brief for an isolated API contract test.", "source": "test-only"
    })
    assert brief.status_code == 200, brief.text

    for n in range(1, 4):
        asset_id = f"WP-20270102-{n:03d}"
        raw = png_bytes(color=(n * 20, 30, 50))
        uploaded = client.put(
            f"/api/cloud/{day}/{asset_id}/image",
            content=raw,
            headers={"X-Image-Origin": "imagegen", "X-Image-Name": asset_id + ".png", "Content-Type": "image/png"},
        )
        assert uploaded.status_code == 200, uploaded.text
        asset_sha = uploaded.json()["sha256"]
        same = client.put(
            f"/api/cloud/{day}/{asset_id}/image",
            content=raw,
            headers={"X-Image-Origin": "imagegen", "X-Image-Name": asset_id + ".png", "Content-Type": "image/png"},
        )
        assert same.status_code == 200 and same.json()["status"] == "already_present"
        conflict = client.put(
            f"/api/cloud/{day}/{asset_id}/image",
            content=png_bytes(color=(240, 10, 10)),
            headers={"X-Image-Origin": "imagegen", "X-Image-Name": asset_id + ".png", "Content-Type": "image/png"},
        )
        assert conflict.status_code == 409
        cover = client.post(f"/api/cloud/{day}/{asset_id}/cover/generate?title=Test%20Wallpaper")
        assert cover.status_code == 200, cover.text
        bundle = client.put(f"/api/cloud/{day}/{asset_id}/package", json={
            "assetSha": asset_sha,
            "drafts": [
                {"platform": p, "title": f"{p} title", "body": "Test copy", "tags": "#test", "time": "20:00"}
                for p in ["小红书", "抖音", "快手", "微信视频号"]
            ]
        })
        assert bundle.status_code == 200, bundle.text

    data = client.get(f"/api/cloud/{day}").json()
    assert data["ready"] is True
    assert len(data["assets"]) == 3
    assert len(data["covers"]) == 3
    assert len(data["drafts"]) == 12
    assert set(data["review"].values()) == {"pending"}

    approved = client.post(f"/api/cloud/{day}/WP-20270102-001/review", json={
        "decision": "approved", "note": "Manual review test"
    })
    assert approved.status_code == 200
    queue = client.get(f"/api/cloud/{day}/publish")
    assert queue.status_code == 200
    assert queue.json()["enabled"] is False
    assert queue.json()["tasks"] == []

def test_windows_worker_generation_queue_and_real_png_completion():
    day = "2027-01-03"
    brief = client.put(f"/api/cloud/{day}/brief", json={
        "date": day, "topic": "Worker test", "style": "东方山水",
        "brief": "A worker queue contract test.", "source": "test-only"
    })
    assert brief.status_code == 200, brief.text
    variants = [
        {"asset_id": f"WP-20270103-{n:03d}", "positive_prompt": f"Original test landscape variant number {n}", "width": 1024, "height": 1792, "seed": n}
        for n in range(1, 4)
    ]
    queued = client.post(f"/api/cloud/{day}/generation-jobs", json={"variants": variants})
    assert queued.status_code == 200, queued.text
    assert len(queued.json()["jobs"]) == 3
    claimed = client.get("/api/worker/jobs/next", headers={"X-Worker-Id": "test-windows-worker"})
    assert claimed.status_code == 200, claimed.text
    job = claimed.json()["job"]
    assert job and job["status"] if "status" in job else job
    completed = client.post(
        f"/api/worker/jobs/{job['job_id']}/complete",
        content=png_bytes(),
        headers={"X-Worker-Id": "test-windows-worker", "Content-Type": "image/png"},
    )
    assert completed.status_code == 200, completed.text
    assert completed.json()["status"] == "completed"
    batch = client.get(f"/api/cloud/{day}").json()
    assert batch["assets"][0]["asset_id"] == job["asset_id"]
    assert batch["generation_jobs"][0]["status"] == "completed"
