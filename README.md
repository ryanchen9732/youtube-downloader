# YouTube 下載器

貼 YouTube 網址,下載成 mp3(純聲音)或 mp4(影片),檔案存到 `/Users/ryanchen/Desktop/Storage`。

## 使用方式

雙擊桌面的「YouTube 下載器.app」→ 瀏覽器自動開 http://localhost:8010 → 貼網址(一行一個,播放清單網址也可以)→ 選格式與畫質 → 開始下載。

- 批次中某支失敗(下架、地區限制、會員限定)不會中斷其他支,最後會顯示成功/失敗數。
- 下載進行中可按「取消下載」:正在抓的那支立刻中止並清掉半成品,還沒開始的標記已取消;已完成的檔案保留。
- 關掉頁面下載不會停(任務在伺服器上跑);重新開頁面會自動接回最近任務的進度畫面。
- 檔名用影片標題;同名檔已存在會自動加 (2)、(3),不覆蓋舊檔。
- mp4 優先選 h264 編碼,確保 QuickTime 雙擊能播;代價是超過 1080p 的超高畫質(通常只有 AV1/VP9 版本)可能拿不到。

## 維護

- **突然抓不到影片**:YouTube 常改版,yt-dlp 靠更新對抗。到專案資料夾跑 `uv sync --upgrade` 通常可解。
- 停伺服器:`pkill -f "uvicorn app.main:app --port 8010"`。注意:伺服器收到關閉訊號會等正在跑的下載做完才退出;重啟後網頁上舊任務的進度會查不到(顯示提示),但那批下載本身仍會跑完。
- 手動啟動:`./launch.sh`(埠 8010,與 youtube2slides 的 8000 不衝突)

## 架構

FastAPI 本機伺服器 + 單頁前端,模式與 youtube2slides 相同:

- `app/downloader.py` — yt-dlp 下載邏輯(展開播放清單、逐支下載、進度回報、防覆蓋)
- `app/jobs.py` — in-memory 任務狀態(重啟即清空)
- `app/main.py` — API 路由
- `app/ffmpeg_path.py` — 雙擊 .app 啟動時 PATH 找不到 Homebrew ffmpeg 的備援
- `static/index.html` — 前端
- `launch.sh` — 一鍵啟動(冪等);桌面 .app 是 osacompile 編的 AppleScript 殼
