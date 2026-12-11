#!/bin/bash
set -euo pipefail

export TZ=Asia/Seoul
export PATH="$HOME/.local/bin:$HOME/.npm-global/bin:$PATH"

cd "$HOME/projects/trend-lab-site"

mkdir -p logs/agents

exec 9>logs/agents/claude-master.lock
flock -n 9 || exit 1

claude -p "
Read docs/operations/CEO_MASTER_ORDER.md.

Review previous logs and existing work.
Resume unfinished tasks without duplication.

Execute CTO, CIO and CMO responsibilities.

Priorities:
1. Oracle service stability.
2. Real-time market data and breaking news.
3. Bitcoin and Tesla market analysis.
4. NH paper trading system validation.
5. Pension database MVP.
6. KB Securities, KB Life and MetLife fund data.
7. Pension asset allocation and fund analytics.
8. Blog content, images, SEO and CTA.
9. Multilingual service and visitor analytics.
10. Codex coordination, testing and deployment.

Preserve working services.
Do not execute live financial orders.
Do not expose credentials.
Verify all market data before publishing.
Report actual results in Korean.
" 2>&1 | tee "logs/agents/claude-$(date +%Y%m%d-%H%M%S).log"

