"""定位 ffmpeg 執行檔。

雙擊桌面圖示(GUI)啟動時,程式的 PATH 不含 Homebrew 的 /opt/homebrew/bin,
shutil.which("ffmpeg") 會查不到。這裡先試 PATH,失敗就備援常見安裝路徑,
讓下載合併與截圖不依賴啟動方式都能找到 ffmpeg。
"""

import shutil
from pathlib import Path

_CANDIDATES = [
    "/opt/homebrew/bin/ffmpeg",  # Apple Silicon Homebrew
    "/usr/local/bin/ffmpeg",     # Intel Homebrew
    "/usr/bin/ffmpeg",
]


def ffmpeg_binary() -> str:
    """回傳 ffmpeg 執行檔路徑;都找不到就回 "ffmpeg" 讓錯誤自然浮現。"""
    found = shutil.which("ffmpeg")
    if found:
        return found
    for c in _CANDIDATES:
        if Path(c).exists():
            return c
    return "ffmpeg"
