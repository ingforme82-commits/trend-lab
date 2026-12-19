#!/usr/bin/env bash
# 📅 미국 실적·IPO 일정 — 오라클 cron 3시간마다(KST 00:40·03:40·06:40·09:40·…), 키: ~/.config/trendlab/keys.env 의 FINNHUB_API_KEY
# 원본 data/earnings.json 하나(실적 items 는 이 작업이 받고, IPO ipos 는 사람이 넣은 것을 보존). 지난 일정은 받을 때마다 지운다.
# bash scripts/oracle_earnings_install.sh install|now|remove|status
set -euo pipefail
D="$(cd "$(dirname "$0")/.." && pwd)"; TAG="# trl-earnings"
LOG="\$HOME/.local/state/trendlab/earnings.log"
LINE="40 */3 * * * cd $D && python3 tools/earnings_cal.py --push >> $LOG 2>&1 $TAG"
case "${1:-status}" in
  install) grep -q '^FINNHUB_API_KEY=' "$HOME/.config/trendlab/keys.env" 2>/dev/null || { echo "키 없음 — 먼저 FINNHUB_API_KEY 저장"; exit 1; }
           mkdir -p "$HOME/.local/state/trendlab"
           { crontab -l 2>/dev/null | grep -v "$TAG" || true; echo "$LINE"; } | crontab -
           echo "등록:"; crontab -l | grep "$TAG";;
  now)     cd "$D" && python3 tools/earnings_cal.py --push;;
  remove)  crontab -l 2>/dev/null | grep -v "$TAG" | crontab - ; echo "해제";;
  status)  crontab -l 2>/dev/null | grep "$TAG" || echo "미등록"; tail -n 8 "$HOME/.local/state/trendlab/earnings.log" 2>/dev/null || true;;
esac
