"""in-memory 任務狀態。單人本機工具,重啟即清空,不需要資料庫。"""

import threading
import uuid
from dataclasses import dataclass, field


@dataclass
class Item:
    """批次中的一支影片。"""
    url: str
    title: str = ""
    status: str = "waiting"     # waiting / downloading / done / error / cancelled
    progress: float = 0.0       # 0~1,單支下載進度
    error: str = ""
    filename: str = ""          # 完成後落地的檔名


@dataclass
class Job:
    id: str
    status: str = "running"     # running / done / error / cancelled
    stage: str = "準備中"        # 目前階段的中文描述
    error: str = ""
    cancel_requested: bool = False   # 使用者按了取消;下載迴圈與進度 hook 會檢查
    items: list[Item] = field(default_factory=list)
    current_index: int = -1     # 目前下載到第幾支(0-based);-1 = 還在展開網址


_jobs: dict[str, Job] = {}
_lock = threading.Lock()


def create() -> Job:
    job = Job(id=uuid.uuid4().hex[:12])
    with _lock:
        _jobs[job.id] = job
    return job


def get(job_id: str) -> Job | None:
    with _lock:
        return _jobs.get(job_id)


def latest() -> Job | None:
    """最近建立的任務(dict 保插入順序)。頁面重開時用來接回進度畫面。"""
    with _lock:
        if not _jobs:
            return None
        return next(reversed(_jobs.values()))


def update(job_id: str, **fields) -> None:
    with _lock:
        job = _jobs.get(job_id)
        if job:
            for k, v in fields.items():
                setattr(job, k, v)


def update_item(job_id: str, index: int, **fields) -> None:
    with _lock:
        job = _jobs.get(job_id)
        if job and 0 <= index < len(job.items):
            for k, v in fields.items():
                setattr(job.items[index], k, v)
