#!/usr/bin/env bash
# 🌙 한국 주식 24시간 무기한 선물 아침 보고 → 슬랙(12/21 운영자). 평일 08:30 KST. 웹훅: ~/.config/trendlab/keys.env 의 SLACK_WEBHOOK_URL
#   bash scripts/oracle_slack_perp_install.sh install|now|remove|status
set -euo pipefail
TL="$(cd "$(dirname "$0")/.." && pwd)"; TAG="# trl-slack-perp"
PY="${TRL_PY:-$HOME/projects/.venvs/trl/bin/python}"; [ -x "$PY" ] || PY="$(command -v python3)"
case "$(date +%z)" in +0900) T="30 8 * * 1-5";; *) T="30 23 * * 0-4";; esac
LINE="$T PATH=/usr/local/bin:/usr/bin:/bin $PY $TL/tools/slack_perp.py --send >> \$HOME/.local/state/trendlab/slack_perp.log 2>&1 $TAG"
case "${1:-status}" in
  install) grep -q '^SLACK_WEBHOOK_URL=' "$HOME/.config/trendlab/keys.env" 2>/dev/null || { echo "❌ SLACK_WEBHOOK_URL 없음"; exit 1; }
           mkdir -p "$HOME/.local/state/trendlab"
           { crontab -l 2>/dev/null | grep -v "$TAG" || true; echo "$LINE"; } | crontab -
           echo "✅ 등록(평일 08:30 KST):"; crontab -l | grep "$TAG"; "$PY" "$TL/tools/slack_perp.py" --send;;
  now)     "$PY" "$TL/tools/slack_perp.py" --send;;
  remove)  crontab -l 2>/dev/null | grep -v "$TAG" | crontab - ; echo "해제";;
  status)  crontab -l 2>/dev/null | grep "$TAG" || echo "미등록"; tail -n 12 "$HOME/.local/state/trendlab/slack_perp.log" 2>/dev/null || true;;
esac
