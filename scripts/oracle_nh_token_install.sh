#!/usr/bin/env bash
# Default dry run. Run only in the approved Oracle cutover window.
set -euo pipefail
export LC_ALL=C
mode=${1:---dry-run}
[[ $# -le 1 && ( "$mode" == --dry-run || "$mode" == --apply ) ]] || exit 2
[[ "$(uname -s)" == Linux && "$(hostname)" == "$(cat "$HOME/.nhplug/issuer-host")" && "$(date +%z)" == +0900 ]] || { echo 'Issuer host/KST mismatch' >&2; exit 1; }
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
py=${TRL_PYTHON:-$HOME/projects/.venvs/trl/bin/python}
for p in "$root" "$py" "$HOME"; do
  [[ "$p" =~ ^/[a-zA-Z0-9_./-]+$ ]] || { echo 'Unsafe cron path' >&2; exit 1; }
done
[[ -x "$py" && -f "$root/tools/nh_token.py" ]] || exit 1
# Refuse other active system cron entries, rather than silently installing duplicates.
pattern='nh_token_issue\.py|nh_token\.py|trl-nh-token'
for file in /etc/crontab /etc/cron.d/* /etc/cron.hourly/* /etc/cron.daily/*; do
  [[ -f "$file" ]] || continue
  [[ -r "$file" ]] || { echo "Cannot inspect $file" >&2; exit 1; }
  if grep -E '^[[:space:]]*[^#[:space:]]' "$file" | grep -Eq "$pattern" ||
     { [[ "${file##*/}" == trl-nh-token ]] && grep -Eq '^[[:space:]]*[^#[:space:]]' "$file"; }; then
    echo "Disable legacy/system issuer first: $file" >&2; exit 1
  fi
done
umask 077
exec 9>"$HOME/.nhplug/cron-install.lock"
flock -x 9
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
if ! crontab -l >"$tmp/old" 2>"$tmp/err"; then
  grep -q '^no crontab for ' "$tmp/err" || { cat "$tmp/err" >&2; exit 1; }
  : >"$tmp/old"
fi
"$py" - "$tmp/old" "$root" "$py" "$HOME" >"$tmp/new" <<'PY'
import re, sys
from pathlib import Path
old, root, py, home = sys.argv[1:]
for line in Path(old).read_text().splitlines():
    if line in ("# BEGIN TRL NH ISSUER", "# END TRL NH ISSUER"):
        continue
    if not line.lstrip().startswith("#") and re.search(r"nh_token_issue\.py|nh_token\.py", line):
        if re.search(r"nh_token_issue\.py|nh_token\.py\s+(scheduled|recover)(\s|$)", line):
            continue
        raise SystemExit("Unknown NH cron command; inspect manually")
    # The legacy Oracle user-cron job is explicitly tagged # trl-nh-token.
    # Replace a scheduled line carrying that exact tag, never arbitrary comments
    # or similarly named jobs; ambiguous wrappers still stop the installation.
    if not line.lstrip().startswith("#") and "trl-nh-token" in line:
        if re.match(r"^\s*(?:@(?:reboot|yearly|annually|monthly|weekly|daily|midnight|hourly)\s+|(?:[0-9A-Za-z*/?,\-]+\s+){5})\S", line) and re.search(r"\s+#\s*trl-nh-token\s*$", line):
            continue
        raise SystemExit("Unknown legacy NH cron wrapper; inspect manually")
    if re.match(r"\s*(CRON_TZ|TZ)\s*=", line) and line.split("=", 1)[1].strip().strip('"\x27') not in ("Asia/Seoul", "ROK"):
        raise SystemExit("Conflicting cron timezone; inspect manually")
    print(line)
print("# BEGIN TRL NH ISSUER")
cmd = f"{py} {root}/tools/nh_token.py"
log = f">> {home}/trendlab/nh_token_cron.log 2>&1"
print(f"25 6 * * * {cmd} scheduled {log}")
print(f"*/10 * * * * {cmd} recover {log}")
print("# END TRL NH ISSUER")
PY
if [[ "$mode" == --apply ]]; then
  mkdir -p "$HOME/trendlab"
  crontab "$tmp/new"
  crontab -l > "$tmp/installed"
  cmp "$tmp/new" "$tmp/installed"
  echo 'Installed exactly one scheduled + one recover; no issuer invoked.'
else
  # Do not print unrelated cron lines (may contain secrets).
  diff -q "$tmp/old" "$tmp/new" >/dev/null && echo 'Already installed.' || echo 'Would replace NH issuer entries; no cron changed.'
  sed -n '/^# BEGIN TRL NH ISSUER$/,/^# END TRL NH ISSUER$/p' "$tmp/new"
fi
