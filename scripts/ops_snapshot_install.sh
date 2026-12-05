#!/usr/bin/env bash
# 방문 현황 스냅숏 크론 등록(12/5). 실행 사용자 crontab 만 쓴다(sudo 불필요). 3시간마다 + 지금 한 번.
#   bash ~/projects/trend-lab-site/scripts/ops_snapshot_install.sh
set -euo pipefail
TL="$(cd "$(dirname "$0")/.." && pwd)"
PY="${TRL_PY:-$HOME/projects/.venvs/trl/bin/python}"; [ -x "$PY" ] || PY="$(command -v python3)"
TAG="# trl-ops-snapshot"
LINE="7 */3 * * * PATH=/usr/local/bin:/usr/bin:/bin $PY $TL/tools/ops_snapshot.py --push >> $HOME/.local/state/trendlab/ops_snapshot.log 2>&1 $TAG"
mkdir -p "$HOME/.local/state/trendlab"
command -v gh >/dev/null && gh auth status >/dev/null 2>&1 || { echo "❌ gh 로그인 필요"; exit 1; }
( crontab -l 2>/dev/null | grep -v "$TAG" || true; echo "$LINE" ) | crontab -
echo "✅ 크론 등록(3시간마다). 지금 한 번 실행:"
"$PY" "$TL/tools/ops_snapshot.py" --push
