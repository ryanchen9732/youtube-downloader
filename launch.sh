#!/bin/bash
# 一鍵啟動 youtube-downloader:伺服器沒在跑就啟動,然後開瀏覽器。
# 供桌面的 .app 雙擊呼叫,也可自己在終端機執行。

DIR="/Users/ryanchen/Desktop/App and websites/youtube-downloader"
URL="http://localhost:8010"

# 雙擊(GUI)啟動時 PATH 不含 Homebrew,補上讓 ffmpeg 等工具找得到
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"

# 伺服器還沒起來才啟動;已在跑就跳過(避免埠被佔用)
if ! /usr/bin/curl -s -o /dev/null "$URL"; then
  cd "$DIR" || exit 1
  # 背景啟動並完全脫離,輸出寫到 log;stdin 導 /dev/null 讓呼叫端能立刻返回
  nohup "$DIR/.venv/bin/uvicorn" app.main:app --port 8010 \
      >> "$DIR/server.log" 2>&1 < /dev/null &
  # 等最多約 15 秒讓它起來
  for _ in $(seq 1 30); do
    /usr/bin/curl -s -o /dev/null "$URL" && break
    sleep 0.5
  done
fi

/usr/bin/open "$URL"
