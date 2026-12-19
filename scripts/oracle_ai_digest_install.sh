#!/usr/bin/env bash
# 🧠 분석 채널 AI 요약 — 오라클 cron (KST 08:05·15:45·22:05). 키: ~/.config/trendlab/keys.env 의 ANTHROPIC_API_KEY
# bash scripts/oracle_ai_digest_install.sh install|now|remove|status
set -euo pipefail
D="$(cd "$(dirname "$0")/.." && pwd)"; TAG="# trl-ai-digest"
case "$(date +%z)" in +0900) T=("5 8 * * *" "45 15 * * *" "5 22 * * *");; *) T=("5 23 * * *" "45 6 * * *" "5 13 * * *");; esac
LINE() { echo "$1 cd $D && python3 tools/ai_digest.py api --push --slack >> \$HOME/.local/state/trendlab/ai_digest.log 2>&1 $TAG"; }
case "${1:-status}" in
  install) grep -q '^ANTHROPIC_API_KEY=' "$HOME/.config/trendlab/keys.env" 2>/dev/null || { echo "키 없음 — 먼저 키 저장"; exit 1; }
           mkdir -p "$HOME/.local/state/trendlab"
           { crontab -l 2>/dev/null | grep -v "$TAG" || true; for t in "${T[@]}"; do LINE "$t"; done; } | crontab -
           echo "등록:"; crontab -l | grep "$TAG";;
  now)     cd "$D" && python3 tools/ai_digest.py api --push --slack;;
  remove)  crontab -l 2>/dev/null | grep -v "$TAG" | crontab - ; echo "해제";;
  status)  crontab -l 2>/dev/null | grep "$TAG" || echo "미등록"; tail -n 5 "$HOME/.local/state/trendlab/ai_digest.log" 2>/dev/null || true;;
esac
