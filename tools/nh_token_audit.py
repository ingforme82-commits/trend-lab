"""Post-cutover Oracle audit. Observe only; never run the issuer or order API."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

import nh_token as T


def fingerprint(path: Path):
    try:
        s = path.stat()
        return (s.st_ino, s.st_size, s.st_mtime_ns)
    except FileNotFoundError:
        return None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--observe-seconds", type=int, default=3600)
    args = parser.parse_args()
    if args.observe_seconds < 0:
        parser.error("observe seconds must be nonnegative")
    T._linux()
    T.read_token()
    cache = T.cache_path()
    issue_log = T.LOG / "nh_token_issue.log"
    before = fingerprint(cache)
    log_before = fingerprint(issue_log)
    checks = []
    for i in range(2):
        try:
            r = subprocess.run([sys.executable, str(Path(__file__).with_name("brokers_check.py")), "--json"],
                               capture_output=True, text=True, timeout=240, check=False)
            p = json.loads(r.stdout)["providers"]
            ok = r.returncode == 0 and bool(p["NH"]["ok"])
            print(f"brokers_check {i+1}: NH={'OK' if ok else 'FAIL'}; Kiwoom={'OK' if p['키움']['ok'] else 'FAIL'}", flush=True)
        except (ValueError, KeyError, OSError, subprocess.TimeoutExpired):
            ok = False
            print(f"brokers_check {i+1}: unavailable", flush=True)
        checks.append(ok)
    after = fingerprint(cache)
    print(f"token mtime before={before[2] if before else 'missing'} after={after[2] if after else 'missing'}", flush=True)
    if not all(checks) or before is None or after != before or fingerprint(issue_log) != log_before:
        print("FAIL: quote check or token/issuance log changed", flush=True)
        return 1
    end = time.monotonic() + args.observe_seconds
    while time.monotonic() < end:
        time.sleep(min(60.0, end - time.monotonic()))
        if fingerprint(cache) != before or fingerprint(issue_log) != log_before:
            print("FAIL: token file or issuance log changed during observation", flush=True)
            return 1
    if args.observe_seconds < 3600:
        print("PASS: short audit only; one-hour acceptance not completed", flush=True)
    else:
        print("PASS: two NH checks, unchanged token, no new issuance log entries for 3600s or more", flush=True)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (T.TokenError, OSError):
        print("FAIL: token status unavailable", file=sys.stderr)
        raise SystemExit(1) from None
