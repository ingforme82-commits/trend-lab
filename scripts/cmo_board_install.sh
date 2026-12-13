#!/usr/bin/env bash
# CMO 보드 크론 등록(12/14 운영자 "PC가 꺼져 있어도 오라클이 CMO 자료를 만들어 두게").
# 실행 사용자 crontab 만 쓴다(sudo 불필요). 10분마다 + 지금 한 번.
#   bash ~/projects/trend-lab-site/scripts/cmo_board_install.sh
# 결과: ~/.local/state/trendlab/cmo-board.html (서버 사본) + 비공개 market-site 저장소 ops-stats/cmo-board.html
set -euo pipefail
TL="$(cd "$(dirname "$0")/.." && pwd)"
PY="${TRL_PY:-$HOME/projects/.venvs/trl/bin/python}"; [ -x "$PY" ] || PY="$(command -v python3)"
TAG="# trl-cmo-board"
LINE="*/10 * * * * PATH=/usr/local/bin:/usr/bin:/bin TZ=Asia/Seoul $PY $TL/tools/cmo_board.py --push >> $HOME/.local/state/trendlab/cmo_board.log 2>&1 $TAG"
mkdir -p "$HOME/.local/state/trendlab"
command -v gh >/dev/null && gh auth status >/dev/null 2>&1 || { echo "❌ gh 로그인 필요"; exit 1; }
( crontab -l 2>/dev/null | grep -v "$TAG" || true; echo "$LINE" ) | crontab -
echo "✅ 크론 등록(10분마다). 지금 한 번 실행:"
"$PY" "$TL/tools/cmo_board.py" --push
