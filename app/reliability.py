"""Durable Sites-facing API. Never publishes to social platforms."""
from __future__ import annotations
import hashlib, json, re, uuid
from datetime import date, datetime, timedelta
from pathlib import Path
from fastapi import Depends, Header, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from PIL import Image, ImageDraw, ImageFont, UnidentifiedImageError

def attach_routes(app):
    from app import main as core
    core.COVER_DIR.mkdir(parents=True, exist_ok=True)
    with core.db() as con:
        cols = {r["name"] for r in con.execute("PRAGMA table_info(assets)").fetchall()}
        if "sha256" not in cols:
            con.execute("ALTER TABLE assets ADD COLUMN sha256 TEXT NOT NULL DEFAULT ''")
        con.executescript("""
        CREATE TABLE IF NOT EXISTS covers(
          asset_id TEXT PRIMARY KEY, filename TEXT NOT NULL, path TEXT NOT NULL,
          width INTEGER NOT NULL, height INTEGER NOT NULL, bytes INTEGER NOT NULL,
          sha256 TEXT NOT NULL, source_sha256 TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS generation_jobs(
          job_id TEXT PRIMARY KEY, day TEXT NOT NULL, asset_id TEXT NOT NULL UNIQUE,
          positive_prompt TEXT NOT NULL, negative_prompt TEXT NOT NULL,
          width INTEGER NOT NULL, height INTEGER NOT NULL, seed INTEGER NOT NULL,
          status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
          worker_id TEXT NOT NULL DEFAULT '', lease_until TEXT NOT NULL DEFAULT '',
          error TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS run_log(
          id TEXT PRIMARY KEY, day TEXT NOT NULL, stage TEXT NOT NULL,
          status TEXT NOT NULL, detail TEXT NOT NULL, created_at TEXT NOT NULL
        );
        """)
    platforms = {"小红书", "抖音", "快手", "微信视频号"}
    id_re = re.compile(r"^WP-(\d{8})-(001|002|003)$")

    class DraftItem(BaseModel):
        platform: str
        title: str = Field(min_length=1, max_length=100)
        body: str = Field(min_length=1, max_length=5000)
        tags: str = ""
        time: str = "20:00"
    class Package(BaseModel):
        assetSha: str
        drafts: list[DraftItem] = Field(min_length=4, max_length=4)

    class GenerationVariant(BaseModel):
        asset_id: str
        positive_prompt: str = Field(min_length=10)
        negative_prompt: str = "text, watermark, logo, signature, copyrighted character"
        width: int = 1024
        height: int = 1792
        seed: int = 0
    class GenerationBatch(BaseModel):
        variants: list[GenerationVariant] = Field(min_length=3, max_length=3)

    def ids(day):
        return [f"WP-{day:%Y%m%d}-{n:03d}" for n in range(1, 4)]
    def digest(raw):
        return hashlib.sha256(raw).hexdigest()
    def image_info(raw, cover=False):
        from io import BytesIO
        try:
            with Image.open(BytesIO(raw)) as im: im.verify()
            with Image.open(BytesIO(raw)) as im: w,h,fmt=im.width,im.height,im.format
        except (UnidentifiedImageError,OSError) as exc:
            raise HTTPException(422, f"Invalid image: {exc}") from exc
        if fmt != "PNG": raise HTTPException(415, "Only PNG is accepted")
        if cover:
            if (w,h)!=(1080,1440): raise HTTPException(422,"Cover must be 1080x1440")
        elif h<1080 or w>=h or abs(w/h-9/16)>=.015:
            raise HTTPException(422,"Original must be 9:16 (tolerance .015), portrait, >=1080px high")
        return w,h
    def asset_row(asset_id):
        with core.db() as con:
            row=con.execute("SELECT * FROM assets WHERE asset_id=?",(asset_id,)).fetchone()
        if not row or not Path(row["path"]).is_file(): raise HTTPException(404,"Original missing from persistent storage")
        raw=Path(row["path"]).read_bytes()
        if not row["sha256"] or digest(raw)!=row["sha256"]: raise HTTPException(409,"Original SHA-256 mismatch")
        return row
    def make_cover(asset_id,title):
        asset=asset_row(asset_id)
        with core.db() as con:
            old=con.execute("SELECT * FROM covers WHERE asset_id=?",(asset_id,)).fetchone()
        if old:
            old_path=Path(old["path"])
            if old["source_sha256"]==asset["sha256"] and old_path.is_file() and digest(old_path.read_bytes())==old["sha256"]:
                return {"filename":old["filename"],"path":old["path"],"width":old["width"],"height":old["height"],"bytes":old["bytes"],"sha256":old["sha256"],"source_sha256":old["source_sha256"],"status":"already_present"}
            raise HTTPException(409,"Existing cover is inconsistent; refusing overwrite")
        source=Image.open(asset["path"]).convert("RGB")
        canvas=Image.new("RGB",(1080,1440),"#111827")
        draw=ImageDraw.Draw(canvas)
        fontfile=next((p for p in ["/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc","/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"] if Path(p).is_file()),None)
        tf=ImageFont.truetype(fontfile,40) if fontfile else ImageFont.load_default()
        sf=ImageFont.truetype(fontfile,24) if fontfile else ImageFont.load_default()
        draw.text((48,38),"AI ORIGINAL WALLPAPER",fill="#F3F4F6",font=sf)
        draw.text((48,84),title[:40],fill="#FFFFFF",font=tf)
        draw.text((48,145),asset_id,fill="#D1D5DB",font=sf)
        scale=min(984/source.width,1090/source.height)
        preview=source.resize((int(source.width*scale),int(source.height*scale)),Image.Resampling.LANCZOS)
        canvas.paste(preview,((1080-preview.width)//2,200+(1090-preview.height)//2))
        draw.text((48,1350),"AI PREVIEW | ORIGINAL ARTWORK",fill="#FFFFFF",font=sf)
        target=core.COVER_DIR/f"{asset_id}-cover.png"
        tmp=core.COVER_DIR/f".{asset_id}-{uuid.uuid4().hex}.tmp.png"
        canvas.save(tmp,format="PNG",optimize=True); tmp.replace(target)
        raw=target.read_bytes(); info={"filename":target.name,"path":str(target),"width":1080,"height":1440,
            "bytes":len(raw),"sha256":digest(raw),"source_sha256":asset["sha256"]}
        with core.db() as con:
            con.execute("""INSERT INTO covers VALUES(?,?,?,?,?,?,?,?,?)
            ON CONFLICT(asset_id) DO UPDATE SET filename=excluded.filename,path=excluded.path,
            width=excluded.width,height=excluded.height,bytes=excluded.bytes,sha256=excluded.sha256,
            source_sha256=excluded.source_sha256,created_at=excluded.created_at""",
            (asset_id,info["filename"],info["path"],1080,1440,len(raw),info["sha256"],info["source_sha256"],core.now_local().isoformat()))
        return info

    @app.post("/api/cloud/{day}/generation-jobs",dependencies=[Depends(core.require_api_access)])
    def create_generation_jobs(day:date,payload:dict):
        try: batch=GenerationBatch.model_validate(payload)
        except Exception as exc: raise HTTPException(422,str(exc)) from exc
        if len(batch.variants)!=3: raise HTTPException(422,"Exactly three variants are required")
        with core.db() as con:
            brief=con.execute("SELECT day FROM briefs WHERE day=?",(day.isoformat(),)).fetchone()
            if not brief: raise HTTPException(409,"Today's brief must exist before generation jobs are queued")
            results=[]
            for v in batch.variants:
                m=id_re.match(v.asset_id)
                if not m or m.group(1)!=day.strftime("%Y%m%d"): raise HTTPException(422,"Generation asset ID/date mismatch")
                existing_asset=con.execute("SELECT sha256 FROM assets WHERE asset_id=?",(v.asset_id,)).fetchone()
                if existing_asset:
                    results.append({"asset_id":v.asset_id,"status":"already_generated","sha256":existing_asset["sha256"]})
                    continue
                old=con.execute("SELECT job_id,status FROM generation_jobs WHERE asset_id=?",(v.asset_id,)).fetchone()
                if old:
                    results.append({"asset_id":v.asset_id,"job_id":old["job_id"],"status":old["status"]})
                    continue
                jid=str(uuid.uuid4()); now=core.now_local().isoformat()
                con.execute("INSERT INTO generation_jobs VALUES(?,?,?,?,?,?,?,?,'queued',0,'','','',?,?)",
                    (jid,day.isoformat(),v.asset_id,v.positive_prompt,v.negative_prompt,v.width,v.height,v.seed, now, now))
                results.append({"asset_id":v.asset_id,"job_id":jid,"status":"queued"})
        return {"date":day.isoformat(),"jobs":results}

    @app.get("/api/worker/jobs/next",dependencies=[Depends(core.require_api_access)])
    def claim_generation_job(worker_id:str=Header(default="",alias="X-Worker-Id")):
        if not worker_id: raise HTTPException(400,"X-Worker-Id is required")
        now=core.now_local(); lease=(now+timedelta(minutes=5)).isoformat()
        with core.db() as con:
            con.execute("BEGIN IMMEDIATE")
            job=con.execute("""SELECT * FROM generation_jobs WHERE attempts<2 AND
                (status='queued' OR (status='processing' AND lease_until<?))
                ORDER BY created_at LIMIT 1""",(now.isoformat(),)).fetchone()
            if not job: return {"job":None}
            con.execute("UPDATE generation_jobs SET status='processing',attempts=attempts+1,worker_id=?,lease_until=?,updated_at=? WHERE job_id=?",
                (worker_id,lease,now.isoformat(),job["job_id"]))
        return {"job":{"job_id":job["job_id"],"date":job["day"],"asset_id":job["asset_id"],
            "positive_prompt":job["positive_prompt"],"negative_prompt":job["negative_prompt"],
            "width":job["width"],"height":job["height"],"seed":job["seed"],"attempt":job["attempts"]+1}}

    @app.post("/api/worker/jobs/{job_id}/complete",dependencies=[Depends(core.require_api_access)])
    async def complete_generation_job(job_id:str,request:Request,
        worker_id:str=Header(default="",alias="X-Worker-Id")):
        raw=await request.body()
        if not raw or len(raw)>core.MAX_UPLOAD_BYTES: raise HTTPException(413,"Empty image or upload too large")
        with core.db() as con: job=con.execute("SELECT * FROM generation_jobs WHERE job_id=?",(job_id,)).fetchone()
        if not job: raise HTTPException(404,"Generation job not found")
        sh=digest(raw)
        if job["status"]=="completed":
            with core.db() as con: old=con.execute("SELECT sha256 FROM assets WHERE asset_id=?",(job["asset_id"],)).fetchone()
            if old and old["sha256"]==sh: return {"job_id":job_id,"status":"already_completed","sha256":sh}
            raise HTTPException(409,"Completed job has different bytes; refusing overwrite")
        if job["status"]!="processing" or job["worker_id"]!=worker_id: raise HTTPException(409,"Job lease does not belong to this worker")
        w,h=image_info(raw)
        target=core.ASSET_DIR/f"{job['asset_id']}.png"; tmp=core.ASSET_DIR/f".{job['asset_id']}-{uuid.uuid4().hex}.tmp.png"
        if target.exists() and digest(target.read_bytes())!=sh: raise HTTPException(409,"Conflicting file exists")
        if not target.exists(): tmp.write_bytes(raw); tmp.replace(target)
        checks={"width":w,"height":h,"bytes":len(raw),"sha256":sh,"origin":"comfyui_worker","worker_id":worker_id}
        with core.db() as con:
            con.execute("""INSERT OR IGNORE INTO assets(asset_id,day,filename,path,width,height,bytes,format,sha256,preflight,review_status,review_note,created_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,'pending','',?)""",
            (job["asset_id"],job["day"],target.name,str(target),w,h,len(raw),"PNG",sh,json.dumps(checks),core.now_local().isoformat()))
            con.execute("UPDATE generation_jobs SET status='completed',lease_until='',error='',updated_at=? WHERE job_id=?",
                (core.now_local().isoformat(),job_id))
        return {"job_id":job_id,"asset_id":job["asset_id"],"status":"completed",**checks}

    @app.post("/api/worker/jobs/{job_id}/fail",dependencies=[Depends(core.require_api_access)])
    def fail_generation_job(job_id:str,payload:dict,worker_id:str=Header(default="",alias="X-Worker-Id")):
        reason=str(payload.get("error","generation failed"))[:1000]
        with core.db() as con:
            job=con.execute("SELECT * FROM generation_jobs WHERE job_id=?",(job_id,)).fetchone()
            if not job: raise HTTPException(404,"Generation job not found")
            if job["status"]!="processing" or job["worker_id"]!=worker_id: raise HTTPException(409,"Job lease does not belong to this worker")
            status="queued" if job["attempts"]<2 else "failed"
            con.execute("UPDATE generation_jobs SET status=?,lease_until='',error=?,updated_at=? WHERE job_id=?",
                (status,reason,core.now_local().isoformat(),job_id))
        return {"job_id":job_id,"status":status,"error":reason}

    @app.get("/api/cloud/batches",dependencies=[Depends(core.require_api_access)])
    def cloud_batches():
        with core.db() as con:
            rows=con.execute("SELECT day FROM briefs ORDER BY day DESC LIMIT 8").fetchall()
        return {"dates":[r["day"] for r in rows]}

    @app.get("/api/cloud/{day}",dependencies=[Depends(core.require_api_access)])
    def cloud_batch(day: date):
        with core.db() as con:
            brief=con.execute("SELECT day,topic,style,brief,source FROM briefs WHERE day=?",(day.isoformat(),)).fetchone()
            assets=con.execute("SELECT * FROM assets WHERE day=? ORDER BY asset_id",(day.isoformat(),)).fetchall()
            covers=con.execute("SELECT * FROM covers WHERE asset_id IN (SELECT asset_id FROM assets WHERE day=?) ORDER BY asset_id",(day.isoformat(),)).fetchall()
            drafts=con.execute("SELECT d.* FROM drafts d JOIN assets a ON a.asset_id=d.asset_id WHERE a.day=? ORDER BY d.asset_id,d.platform",(day.isoformat(),)).fetchall()
            jobs=con.execute("SELECT job_id,asset_id,status,attempts,error,updated_at FROM generation_jobs WHERE day=? ORDER BY asset_id",(day.isoformat(),)).fetchall()
        valid_assets=[]
        for a in assets:
            p=Path(a["path"])
            if p.is_file() and a["sha256"] and digest(p.read_bytes())==a["sha256"]: valid_assets.append(a)
        ash={a["asset_id"]:a["sha256"] for a in valid_assets}
        valid_covers=[]
        for c in covers:
            p=Path(c["path"])
            if p.is_file() and c["source_sha256"]==ash.get(c["asset_id"]) and digest(p.read_bytes())==c["sha256"]: valid_covers.append(c)
        aids={a["asset_id"] for a in valid_assets}; cids={c["asset_id"] for c in valid_covers}
        counts={a:0 for a in aids}
        for d in drafts:
            if d["asset_id"] in counts: counts[d["asset_id"]]+=1
        missing={"assets":[x for x in ids(day) if x not in aids],
                 "covers":[x for x in ids(day) if x not in cids],
                 "drafts":{x:4-counts.get(x,0) for x in ids(day) if counts.get(x,0)!=4}}
        unique_drafts={(d["asset_id"],d["platform"]) for d in drafts if d["asset_id"] in aids and d["platform"] in platforms}
        ready=bool(brief) and len(aids)==3 and len(cids)==3 and len(unique_drafts)==12 and all(counts.get(x,0)==4 for x in ids(day))
        return {"date":day.isoformat(),"brief":dict(brief) if brief else None,
          "assets":[{"asset_id":a["asset_id"],"filename":a["filename"],"width":a["width"],"height":a["height"],"bytes":a["bytes"],"sha256":a["sha256"],"review_status":a["review_status"]} for a in valid_assets],
          "covers":[{"asset_id":c["asset_id"],"filename":c["filename"],"width":c["width"],"height":c["height"],"bytes":c["bytes"],"sha256":c["sha256"],"source_sha256":c["source_sha256"]} for c in valid_covers],
          "drafts":[{"asset_id":d["asset_id"],"platform":d["platform"],"title":d["title"],"body":d["body"],"tags":d["hashtags"],"time":d["suggested_time"]} for d in drafts],
          "missing":missing,"ready":ready,"generation_jobs":[dict(j) for j in jobs],"review":{a["asset_id"]:a["review_status"] for a in valid_assets},
          "publishing":{"enabled":False,"reason":"Disabled until official OAuth and self-only visibility verification are implemented."}}

    @app.put("/api/cloud/{day}/brief",dependencies=[Depends(core.require_api_access)])
    def put_brief(day:date,payload:dict):
        try: b=core.Brief.model_validate(payload)
        except Exception as exc: raise HTTPException(422,str(exc)) from exc
        if b.date!=day: raise HTTPException(422,"Brief date must match URL")
        raw=b.model_dump(mode="json"); encoded=json.dumps(raw,ensure_ascii=False)
        with core.db() as con:
            old=con.execute("SELECT raw_json FROM briefs WHERE day=?",(day.isoformat(),)).fetchone()
            if old and old["raw_json"]!=encoded: raise HTTPException(409,"Different brief exists; refusing overwrite")
            con.execute("INSERT OR IGNORE INTO briefs VALUES(?,?,?,?,?,?,?)",
              (day.isoformat(),b.topic,b.style,b.brief,b.source,encoded,core.now_local().isoformat()))
        return {"status":"present" if old else "imported","date":day.isoformat(),"topic":b.topic}

    @app.put("/api/cloud/{day}/{asset_id}/image",dependencies=[Depends(core.require_api_access)])
    async def put_image(day:date,asset_id:str,request:Request,
        x_image_origin:str=Header(default="",alias="X-Image-Origin"),
        x_image_name:str=Header(default="",alias="X-Image-Name"),
        x_image_prompt:str=Header(default="",alias="X-Image-Prompt"),
        x_library_id:str=Header(default="",alias="X-Library-Id")):
        m=id_re.match(asset_id)
        if not m or m.group(1)!=day.strftime("%Y%m%d"): raise HTTPException(422,"Asset ID/date mismatch")
        if x_image_origin!="imagegen": raise HTTPException(422,"X-Image-Origin must be imagegen")
        raw=await request.body()
        if not raw or len(raw)>core.MAX_UPLOAD_BYTES: raise HTTPException(413,"Empty image or upload too large")
        w,h=image_info(raw); sh=digest(raw)
        with core.db() as con: old=con.execute("SELECT sha256 FROM assets WHERE asset_id=?",(asset_id,)).fetchone()
        if old:
            if old["sha256"]==sh: return {"asset_id":asset_id,"status":"already_present","sha256":sh}
            raise HTTPException(409,"Different bytes already stored for this ID; refusing overwrite")
        target=core.ASSET_DIR/f"{asset_id}.png"
        if target.exists() and digest(target.read_bytes())!=sh: raise HTTPException(409,"Orphaned file with different bytes exists; refusing overwrite")
        tmp=core.ASSET_DIR/f".{asset_id}-{uuid.uuid4().hex}.tmp.png"
        if not target.exists(): tmp.write_bytes(raw); tmp.replace(target)
        checks={"width":w,"height":h,"bytes":len(raw),"sha256":sh,"origin":x_image_origin,"source_name":x_image_name,"source_prompt":x_image_prompt,"library_id":x_library_id}
        with core.db() as con:
            con.execute("""INSERT INTO assets(asset_id,day,filename,path,width,height,bytes,format,sha256,preflight,review_status,review_note,created_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,'pending','',?)""",
            (asset_id,day.isoformat(),target.name,str(target),w,h,len(raw),"PNG",sh,json.dumps(checks,ensure_ascii=False),core.now_local().isoformat()))
        return {"asset_id":asset_id,"status":"stored",**checks,"review_status":"pending"}

    @app.put("/api/cloud/{day}/{asset_id}/cover",dependencies=[Depends(core.require_api_access)])
    async def put_cover(day:date,asset_id:str,request:Request,x_asset_sha:str=Header(default="",alias="X-Asset-Sha")):
        asset=asset_row(asset_id)
        if asset["day"]!=day.isoformat() or x_asset_sha!=asset["sha256"]: raise HTTPException(409,"Cover date/source SHA mismatch")
        raw=await request.body()
        if not raw or len(raw)>core.MAX_UPLOAD_BYTES: raise HTTPException(413,"Empty cover or upload too large")
        w,h=image_info(raw,cover=True); sh=digest(raw)
        with core.db() as con:
            old=con.execute("SELECT sha256,source_sha256 FROM covers WHERE asset_id=?",(asset_id,)).fetchone()
            if old and (old["sha256"]!=sh or old["source_sha256"]!=x_asset_sha): raise HTTPException(409,"Different cover already exists; refusing overwrite")
        target=core.COVER_DIR/f"{asset_id}-cover.png"; tmp=core.COVER_DIR/f".{asset_id}-{uuid.uuid4().hex}.tmp.png"
        tmp.write_bytes(raw); tmp.replace(target)
        with core.db() as con:
            con.execute("INSERT OR IGNORE INTO covers VALUES(?,?,?,?,?,?,?,?,?)",
             (asset_id,target.name,str(target),w,h,len(raw),sh,x_asset_sha,core.now_local().isoformat()))
        return {"asset_id":asset_id,"status":"stored","width":w,"height":h,"bytes":len(raw),"sha256":sh,"source_sha256":x_asset_sha}

    @app.put("/api/cloud/{day}/{asset_id}/package",dependencies=[Depends(core.require_api_access)])
    def put_package(day:date,asset_id:str,payload:dict):
        try: bundle=Package.model_validate(payload)
        except Exception as exc: raise HTTPException(422,str(exc)) from exc
        asset=asset_row(asset_id)
        if asset["day"]!=day.isoformat() or asset["sha256"]!=bundle.assetSha: raise HTTPException(409,"Package source/date mismatch")
        names={d.platform for d in bundle.drafts}
        if names!=platforms or len(names)!=4: raise HTTPException(422,"Exactly one draft per supported platform is required")
        if any(d.time not in {"12:00","20:00"} for d in bundle.drafts): raise HTTPException(422,"Time must be 12:00 or 20:00")
        with core.db() as con:
            for d in bundle.drafts:
                old=con.execute("SELECT id FROM drafts WHERE asset_id=? AND platform=? ORDER BY rowid DESC LIMIT 1",(asset_id,d.platform)).fetchone()
                if old: con.execute("UPDATE drafts SET title=?,body=?,hashtags=?,suggested_time=? WHERE id=?",(d.title,d.body,d.tags,d.time,old["id"]))
                else: con.execute("INSERT INTO drafts VALUES(?,?,?,?,?,?,?)",(str(uuid.uuid4()),asset_id,d.platform,d.title,d.body,d.tags,d.time))
        return {"asset_id":asset_id,"status":"stored","count":4,"platforms":sorted(names)}

    @app.post("/api/cloud/{day}/{asset_id}/cover/generate",dependencies=[Depends(core.require_api_access)])
    def generate_cover(day:date,asset_id:str,title:str="AI Wallpaper"):
        asset=asset_row(asset_id)
        if asset["day"]!=day.isoformat(): raise HTTPException(404,"Asset date mismatch")
        return create_cover(asset_id,title)

    @app.get("/api/cloud/{day}/{asset_id}/image",dependencies=[Depends(core.require_api_access)])
    def get_image(day:date,asset_id:str):
        a=asset_row(asset_id)
        if a["day"]!=day.isoformat(): raise HTTPException(404,"Asset not in batch")
        return FileResponse(a["path"],media_type="image/png",filename=a["filename"])

    @app.get("/api/cloud/{day}/{asset_id}/cover",dependencies=[Depends(core.require_api_access)])
    def get_cover(day:date,asset_id:str):
        a=asset_row(asset_id)
        if a["day"]!=day.isoformat(): raise HTTPException(404,"Asset not in batch")
        with core.db() as con: c=con.execute("SELECT * FROM covers WHERE asset_id=?",(asset_id,)).fetchone()
        if not c or not Path(c["path"]).is_file(): raise HTTPException(404,"Cover missing")
        raw=Path(c["path"]).read_bytes()
        if digest(raw)!=c["sha256"] or c["source_sha256"]!=a["sha256"]: raise HTTPException(409,"Cover checksum mismatch")
        return FileResponse(c["path"],media_type="image/png",filename=c["filename"])

    @app.post("/api/cloud/{day}/{asset_id}/review",dependencies=[Depends(core.require_api_access)])
    def human_review(day:date,asset_id:str,payload:dict):
        try: review=core.Review.model_validate(payload)
        except Exception as exc: raise HTTPException(422,str(exc)) from exc
        a=asset_row(asset_id)
        if a["day"]!=day.isoformat(): raise HTTPException(404,"Asset not in batch")
        if review.decision not in {"approved","rejected"}: raise HTTPException(422,"Invalid review decision")
        with core.db() as con:
            c=con.execute("SELECT * FROM covers WHERE asset_id=?",(asset_id,)).fetchone()
            n=con.execute("SELECT COUNT(DISTINCT platform) AS n FROM drafts WHERE asset_id=?",(asset_id,)).fetchone()["n"]
        cover_valid=bool(c and c["source_sha256"]==a["sha256"] and Path(c["path"]).is_file() and digest(Path(c["path"]).read_bytes())==c["sha256"])
        if review.decision=="approved" and (not cover_valid or n!=4):
            raise HTTPException(409,"Approval blocked: matching cover and four drafts are required")
        with core.db() as con: con.execute("UPDATE assets SET review_status=?,review_note=? WHERE asset_id=?",(review.decision,review.note,asset_id))
        return {"asset_id":asset_id,"review_status":review.decision,"human_action":True}

    @app.get("/api/cloud/{day}/publish",dependencies=[Depends(core.require_api_access)])
    def publish_queue(day:date):
        b=cloud_batch(day)
        return {"date":day.isoformat(),"enabled":False,"tasks":[],"batch_ready":b["ready"],
                "reason":"Publishing remains disabled until official OAuth and private-visibility verification are implemented."}
