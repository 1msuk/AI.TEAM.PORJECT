@echo off
REM 윈도우용 실행 파일. 이 파일을 더블클릭하세요.
REM 처음 한 번은 필요한 프로그램을 설치하느라 1~2분 걸립니다.
chcp 65001 >nul
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
  echo Python이 필요합니다. https://www.python.org/downloads/ 에서 설치할 때 "Add python.exe to PATH"를 꼭 체크하세요.
  pause
  exit /b 1
)
if not exist .venv python -m venv .venv
call .venv\Scripts\activate.bat
pip install -q -r requirements.txt
if not exist .env copy .env.example .env >nul

echo.
echo   서버가 켜졌습니다. 브라우저에서 http://localhost:8000 을 여세요.
echo   끄려면 이 창을 닫거나 Ctrl + C 를 누르세요.
echo.
start "" http://localhost:8000
python -m uvicorn app.main:app --app-dir backend --port 8000
pause
