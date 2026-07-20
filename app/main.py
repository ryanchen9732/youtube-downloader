"""FastAPI 路由:建立下載任務、查詢進度、打開資料夾、前端頁面。"""

import subprocess
from pathlib import Path

from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import downloader, jobs

BASE_DIR = Path(__file__).resolve().parent.parent

app = FastAPI(title="youtube-downloader")


class JobRequest(BaseModel):
    urls: list[str]
    format: str          # mp3 / mp4
    quality: str = "best"   # 720 / 1080 / best(mp3 忽略)


@app.post("/api/jobs")
def create_job(req: JobRequest, background: BackgroundTasks):
    urls = [u.strip() for u in req.urls if u.strip()]
    if not urls:
        raise HTTPException(status_code=400, detail="請至少貼一個網址。")
    if req.format not in downloader.FORMATS:
        raise HTTPException(status_code=400, detail=f"不支援的格式:{req.format}")
    if req.quality not in downloader.QUALITIES:
        raise HTTPException(status_code=400, detail=f"不支援的畫質:{req.quality}")

    job = jobs.create()
    background.add_task(downloader.run, job.id, urls, req.format, req.quality)
    return {"job_id": job.id}


@app.get("/api/latest-job")
def latest_job():
    """頁面載入時查最近的任務,讓關掉頁面再開能接回進度畫面。"""
    job = jobs.latest()
    if not job:
        return {"job_id": None}
    return {"job_id": job.id, "status": job.status}


@app.post("/api/jobs/{job_id}/cancel")
def cancel_job(job_id: str):
    job = jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="找不到這個任務。")
    if job.status == "running":
        jobs.update(job_id, cancel_requested=True, stage="取消中")
    return {"ok": True}


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str):
    job = jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="找不到這個任務。")
    return {
        "status": job.status,
        "stage": job.stage,
        "error": job.error,
        "current_index": job.current_index,
        "items": [{
            "title": it.title or it.url,
            "status": it.status,
            "progress": round(it.progress, 3),
            "error": it.error,
            "filename": it.filename,
        } for it in job.items],
    }


@app.post("/api/open-folder")
def open_folder():
    subprocess.run(["open", str(downloader.STORAGE_DIR)], check=False)
    return {"ok": True}


# 放最後:/ 直接回 index.html
app.mount("/", StaticFiles(directory=BASE_DIR / "static", html=True), name="static")
