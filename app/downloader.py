"""yt-dlp 下載邏輯:展開網址(含播放清單)、逐支下載 mp3/mp4、回報進度。

單支失敗不中斷整批;檔名撞名自動加 (2)、(3),絕不覆蓋 Storage 既有檔案。
使用者可隨時取消:正在下載的那支立刻中止並清掉半成品,未開始的標記已取消。
"""

import re
from glob import escape as glob_escape
from pathlib import Path

import yt_dlp
from yt_dlp.utils import sanitize_filename

from . import jobs
from .ffmpeg_path import ffmpeg_binary

STORAGE_DIR = Path("/Users/ryanchen/Desktop/Storage")
QUALITIES = ("720", "1080", "best")
FORMATS = ("mp3", "mp4")


class DownloadError(Exception):
    pass


class Cancelled(Exception):
    """使用者取消。從進度 hook 一路往外丟,讓 yt-dlp 立刻停下。"""


def _cancel_requested(job_id: str) -> bool:
    job = jobs.get(job_id)
    return bool(job and job.cancel_requested)


def _base_opts() -> dict:
    return {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": False,
        "ffmpeg_location": ffmpeg_binary(),
    }


def expand_urls(urls: list[str]) -> list[jobs.Item]:
    """把使用者貼的網址展開成逐支影片;播放清單攤平成多個 Item。

    展開失敗的網址仍產生一個 error Item,讓前端看得到是哪個網址壞掉。
    """
    items: list[jobs.Item] = []
    opts = _base_opts() | {"extract_flat": "in_playlist"}
    with yt_dlp.YoutubeDL(opts) as ydl:
        for url in urls:
            try:
                info = ydl.extract_info(url, download=False)
            except Exception as e:
                items.append(jobs.Item(url=url, status="error",
                                       error=f"無法讀取這個網址:{e}"))
                continue
            entries = info.get("entries")
            if entries is None:
                items.append(jobs.Item(url=url, title=info.get("title", "")))
            else:
                for entry in entries:
                    entry_url = entry.get("url") or entry.get("webpage_url") or ""
                    if not entry_url:
                        continue
                    items.append(jobs.Item(url=entry_url,
                                           title=entry.get("title", "")))
    return items


def _unique_path(title: str, ext: str) -> Path:
    """依標題產生不撞名的輸出路徑:已存在就加 (2)、(3)…"""
    base = sanitize_filename(title, restricted=False) or "untitled"
    candidate = STORAGE_DIR / f"{base}.{ext}"
    n = 2
    while candidate.exists():
        candidate = STORAGE_DIR / f"{base} ({n}).{ext}"
        n += 1
    return candidate


def _format_opts(fmt: str, quality: str) -> dict:
    if fmt == "mp3":
        return {
            "format": "bestaudio/best",
            "postprocessors": [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "0",   # 最佳 VBR
            }],
        }
    # 優先 h264(avc1):QuickTime 播不了 AV1/VP9,寧可犧牲 4K 也要雙擊能播
    if quality == "best":
        fmt_str = ("bestvideo[vcodec^=avc1]+bestaudio[ext=m4a]/"
                   "bestvideo[ext=mp4]+bestaudio[ext=m4a]/"
                   "bestvideo+bestaudio/best")
    else:
        h = int(quality)
        fmt_str = (f"bestvideo[height<={h}][vcodec^=avc1]+bestaudio[ext=m4a]/"
                   f"bestvideo[height<={h}][ext=mp4]+bestaudio[ext=m4a]/"
                   f"bestvideo[height<={h}]+bestaudio/best[height<={h}]")
    return {"format": fmt_str, "merge_output_format": "mp4"}


def _cleanup_partials(out_path: Path) -> None:
    """取消後清掉 yt-dlp 留下的半成品:.part、.ytdl、分流暫存,
    以及還沒轉成最終格式的來源檔(如 mp3 模式下載到一半取消時的 .webm)。"""
    stem = out_path.with_suffix("").name
    for p in out_path.parent.glob(glob_escape(stem) + ".*"):
        if p == out_path:
            continue
        rest = p.name[len(stem):]
        if (".part" in rest or rest.endswith(".ytdl") or re.match(r"^\.f\d+\.", rest)
                or re.match(r"^\.(webm|m4a|opus|ogg|mp4|mkv|mp3)$", rest)):
            p.unlink(missing_ok=True)
    # 轉檔中途被取消的半成品最終檔也不留
    out_path.unlink(missing_ok=True)


def _download_one(job_id: str, index: int, item: jobs.Item,
                  fmt: str, quality: str) -> None:
    """下載單支影片。任何失敗丟 DownloadError;使用者取消丟 Cancelled。"""

    def hook(d: dict) -> None:
        if _cancel_requested(job_id):
            raise Cancelled()
        if d.get("status") != "downloading":
            return
        total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
        if total:
            jobs.update_item(job_id, index,
                             progress=min(d.get("downloaded_bytes", 0) / total, 1.0))

    def pp_hook(d: dict) -> None:
        # 下載完成後的轉檔/合併階段也要能攔到取消
        if _cancel_requested(job_id):
            raise Cancelled()

    # 先抓標題決定檔名(撞名加編號),再用固定檔名下載
    probe_opts = _base_opts() | {"noplaylist": True}
    try:
        with yt_dlp.YoutubeDL(probe_opts) as ydl:
            info = ydl.extract_info(item.url, download=False)
    except Exception as e:
        raise DownloadError(f"讀取影片資訊失敗:{e}") from e

    title = info.get("title") or "untitled"
    out_path = _unique_path(title, fmt)
    jobs.update_item(job_id, index, title=title, status="downloading")
    if _cancel_requested(job_id):
        raise Cancelled()

    # outtmpl 是模板語法,檔名中的 % 要跳脫成 %%
    outtmpl = str(out_path.with_suffix("")).replace("%", "%%") + ".%(ext)s"
    dl_opts = _base_opts() | _format_opts(fmt, quality) | {
        "noplaylist": True,
        "outtmpl": outtmpl,
        "progress_hooks": [hook],
        "postprocessor_hooks": [pp_hook],
    }
    try:
        with yt_dlp.YoutubeDL(dl_opts) as ydl:
            ydl.download([item.url])
    except Cancelled:
        _cleanup_partials(out_path)
        raise
    except Exception as e:
        # yt-dlp 可能把 hook 丟的 Cancelled 包成自己的錯誤型別;
        # 只要取消旗標有立起來,一律當取消處理並清半成品
        if _cancel_requested(job_id):
            _cleanup_partials(out_path)
            raise Cancelled() from None
        raise DownloadError(f"下載失敗:{e}") from e

    if not out_path.exists():
        raise DownloadError("下載結束但找不到輸出檔,可能是格式轉換失敗。")
    jobs.update_item(job_id, index, status="done", progress=1.0,
                     filename=out_path.name)


def run(job_id: str, urls: list[str], fmt: str, quality: str) -> None:
    """整批下載,由 BackgroundTasks 呼叫。"""
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)

    jobs.update(job_id, stage="展開網址中")
    items = expand_urls(urls)
    if not items:
        jobs.update(job_id, status="error", error="沒有可下載的影片。")
        return
    jobs.update(job_id, items=items)

    was_cancelled = False
    for i, item in enumerate(items):
        if item.status == "error":   # 展開階段就壞掉的網址
            continue
        if _cancel_requested(job_id):
            was_cancelled = True
            break
        jobs.update(job_id, current_index=i,
                    stage=f"下載中(第 {i + 1}/{len(items)} 支)")
        try:
            _download_one(job_id, i, item, fmt, quality)
        except Cancelled:
            was_cancelled = True
            break
        except DownloadError as e:
            jobs.update_item(job_id, i, status="error", error=str(e))

    if was_cancelled:
        for j, it in enumerate(items):
            if it.status in ("waiting", "downloading"):
                jobs.update_item(job_id, j, status="cancelled", progress=0.0)

    done = sum(1 for it in items if it.status == "done")
    failed = sum(1 for it in items if it.status == "error")
    if was_cancelled:
        stage = f"已取消:成功 {done} 支" + (f",失敗 {failed} 支" if failed else "")
        jobs.update(job_id, status="cancelled", stage=stage, current_index=-1)
    else:
        stage = f"完成:成功 {done} 支" + (f",失敗 {failed} 支" if failed else "")
        jobs.update(job_id, status="done", stage=stage, current_index=-1)
