@echo off
chcp 65001 >nul
cd /d "%~dp0"
title ONE桌遊查詢網站
echo 正在準備 ONE桌遊查詢網站，請稍候...

if not exist .venv\Scripts\python.exe (
  echo 第一次執行：建立虛擬環境 .venv ...
  py -m venv .venv 2>nul
  if not exist .venv\Scripts\python.exe python -m venv .venv
)
if not exist .venv\Scripts\python.exe (
  echo [錯誤] 找不到 Python，請先安裝 Python 3.11 以上版本，並勾選 Add python.exe to PATH。
  pause
  exit /b 1
)

.venv\Scripts\python.exe -c "import httpx, bs4, playwright" 2>nul
if errorlevel 1 (
  echo 第一次執行：安裝需要的套件（httpx、beautifulsoup4、playwright） ...
  .venv\Scripts\python.exe -m pip install -r requirements.txt
  if errorlevel 1 (
    echo [錯誤] 套件安裝失敗，請確認網路後再雙擊一次。
    pause
    exit /b 1
  )
)

echo 網站啟動中，瀏覽器會自動開啟 http://localhost:8000
echo 要停止網站：在這個視窗按 Ctrl+C，或直接關閉視窗。
start "" /min cmd /c "timeout /t 2 >nul & start http://localhost:8000"
.venv\Scripts\python.exe app.py
echo.
echo 網站已停止。若上面有錯誤訊息，請截圖或複製給 Muse。
pause
