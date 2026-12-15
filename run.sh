#!/usr/bin/env bash
# 맥·리눅스용 실행 파일. 터미널에서 ./run.sh 로 실행합니다.
# 처음 한 번은 필요한 프로그램을 설치하느라 1~2분 걸립니다.
set -e
cd "$(dirname "$0")"

if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3가 필요합니다. https://www.python.org/downloads/ 에서 설치해 주세요."
  exit 1
fi
[ -d .venv ] || python3 -m venv .venv
source .venv/bin/activate
pip install -q -r requirements.txt
[ -f .env ] || cp .env.example .env

PORT="${PORT:-8000}"
echo ""
echo "  서버가 켜졌습니다. 브라우저에서 http://localhost:${PORT} 을 여세요."
echo "  끄려면 이 창에서 Ctrl + C 를 누르세요."
echo ""
python -m uvicorn app.main:app --app-dir backend --port "${PORT}"
