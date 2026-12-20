"""NH 공식 현재가 → KORU·SOXL 공개 시세. 인증정보·계좌정보는 저장/출력하지 않는다."""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import us_session

BASE = "https://api.nhplug.com:8443"
REPO = "ingforme82-commits/trend-lab"
SESSIONS = {"0": "pre", "1": "reg", "2": "post", "3": "day"}
NO_WINDOW = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
STATUS = Path.home() / ".cache" / "trl-nh-quotes-status.json"


def write_status(ok, stage, error=None):
    STATUS.parent.mkdir(parents=True, exist_ok=True)
    entry = json.dumps({
        "checked_at": int(time.time() * 1000), "ok": ok, "stage": stage, "error": error,
    })
    temp = STATUS.with_suffix(".tmp")
    temp.write_text(entry, encoding="utf-8")
    temp.replace(STATUS)
    history = STATUS.with_name("trl-nh-quotes-history.jsonl")
    if history.exists() and history.stat().st_size >= 1024 * 1024:
        history.replace(history.with_suffix(".previous.jsonl"))
    with history.open("a", encoding="utf-8") as log:
        log.write(entry + "\n")


def request(path, payload, token=None):
    headers = {"Content-Type": "application/json; charset=UTF-8"}
    if token:
        headers["Authorization"] = "Bearer " + token
        body = json.dumps(payload).encode()
    else:
        path += "?" + urllib.parse.urlencode(payload)
        body = b""
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    with urllib.request.urlopen(urllib.request.Request(BASE + path, data=body, headers=headers), timeout=20) as response:
        return json.load(response)


def credentials(path):
    values = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        match = re.match(r"\s*(?:(?:NH|NHPLUG)[_ ])?(app[_\s]*key|app[_\s]*secret(?:[_\s]*key)?)\s*[:=]\s*(.*?)\s*$", line, re.I)
        if match:
            key = "secret" if "secret" in match[1].lower() else "key"
            values[key] = match[2].strip("\"'")
    if not values.get("key") or not values.get("secret"):
        raise ValueError("NH credential format")
    return values


def access_token(path, force=False):
    # [단일 발급처 2026-12-20] NH는 앱키당 최신 토큰 1개만 유효 → 서버의 nhplug 공유 캐시(~/.nhplug) 하나만 쓴다.
    #   자체 캐시로 따로 받으면 다른 코드의 토큰을 무효로 만들어 재발급 핑퐁(보안 알림 폭주)이 난다.
    try:
        site = "/home/ubuntu/projects/.venvs/trl/lib/python3.12/site-packages"
        if os.path.isdir(site) and site not in sys.path:
            sys.path.append(site)
        from nhplug import auth as _nh_auth
        keys = credentials(path)
        os.environ.setdefault("NHPLUG_APP_KEY", keys["key"])
        os.environ.setdefault("NHPLUG_APP_SECRET", keys["secret"])
        if force:
            _nh_auth.clear_token()
        return _nh_auth.get_token(force=force)
    except ImportError:
        return _access_token_direct(path, force)


def _access_token_direct(path, force=False):
    # 사용자 전용 로컬 캐시: 공개 저장소 밖에 둔다.
    # force: 서버가 '유효하지 않은 token'(IGW40043)이라 하면 캐시를 버리고 새로 받는다 — 같은 키로 모의매매(nhplug)가
    #        새 토큰을 받으면 이 캐시 토큰이 만료 전에 무효가 된다(11/13 healthcheck 'NH API HTTP 400' 원인).
    cache = Path.home() / ".cache" / "trl-nh-quotes-token.json"
    try:
        saved = json.loads(cache.read_text(encoding="utf-8"))
        if not force and saved["expires"] > time.time() + 120:
            return saved["token"]
    except (OSError, ValueError, KeyError):
        pass
    keys = credentials(path)
    data = request("/oauth2/token", {"appkey": keys["key"], "appsecretkey": keys["secret"], "grant_type": "client_credentials", "scope": "oob"})
    token = data["access_token"]
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps({"token": token, "expires": time.time() + int(data["expires_in"])}), encoding="utf-8")
    return token


def normalize(row, checked_at):
    sess = SESSIONS.get(str(row.get("marketperiod_cls")))
    px, base = float(row["trdprc"]), float(row["normal_trdprc"])
    if not sess or px <= 0 or base <= 0:
        raise ValueError("NH quote unavailable")
    source_date = str(row.get("trade_date", ""))
    try:
        trade_day = datetime.strptime(source_date, "%Y%m%d").date()
        checked_day = datetime.fromtimestamp(
            checked_at / 1000, timezone(timedelta(hours=-5))
        ).date()
        # Extended sessions can carry the prior US trade date.
        recent_trade_day = 0 <= (checked_day - trade_day).days <= 1
    except ValueError:
        recent_trade_day = False
    live = sess != "reg" and recent_trade_day
    return {"sess": sess, "px": px, "base": base, "change": round(px - base, 4), "chg": round((px / base - 1) * 100, 2),
            "checked_at": checked_at, "source": "NH투자증권", "source_date": row.get("trade_date"), "source_time": row.get("quote_time"),
            "live": live, "stale": not live,
            **(us_session.from_nh(row, checked_at / 1000) or {})}   # 12/1 공통 모델(세션·거래일·venue·정규장 종가·최근가)


def gh(args, payload=None):
    if payload is None:
        result = subprocess.run(["gh", "api", *args], capture_output=True, text=True, encoding="utf-8", timeout=35, creationflags=NO_WINDOW)
    else:
        with tempfile.TemporaryDirectory(prefix="trl-nh-") as directory:
            path = Path(directory) / "request.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            result = subprocess.run(["gh", "api", *args, "--input", str(path)], capture_output=True, text=True, encoding="utf-8", timeout=35, creationflags=NO_WINDOW)
    if result.returncode:
        raise RuntimeError("GitHub quote publish failed")
    return json.loads(result.stdout)


def publish(data):
    endpoint = f"repos/{REPO}/contents/nh-quotes.json"
    try:
        current = gh([endpoint + "?ref=quotes"])
    except RuntimeError:
        current = {}
    payload = {"branch": "quotes", "message": "NH KORU·SOXL 현재 시세 자동 갱신", "content": base64.b64encode(json.dumps(data, ensure_ascii=False).encode()).decode()}
    if current.get("sha"):
        payload["sha"] = current["sha"]
    gh(["--method", "PUT", endpoint], payload)


def current_quote(sym, token):
    try:
        return request("/gbstock/quote/v1/current", {"Input_0": {"iem_cd": sym}}, token)
    except urllib.error.HTTPError as error:
        if error.code in (400, 401):
            try:
                return json.load(error)
            except (ValueError, UnicodeError):
                pass
        raise


def main():
    parser = argparse.ArgumentParser()
    # 키 파일 위치: 환경변수 → 바탕화면 NH.txt → ~/.nhplug/.env (11/8 바탕화면 파일이 없어 멈췄던 문제)
    keyfile = next((p for p in (os.environ.get("NH_APP_KEY_FILE"), r"D:\Desktop\NH.txt", str(Path.home() / ".nhplug" / ".env")) if p and Path(p).is_file()),
                   str(Path.home() / ".nhplug" / ".env"))
    parser.add_argument("--credentials", type=Path, default=Path(keyfile))
    parser.add_argument("--publish", action="store_true")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    stage = "token"
    try:
        token = access_token(args.credentials)
        refreshed = False
        rows = []
        for sym in ("KORU", "SOXL"):
            stage = "quote"
            response = current_quote(sym, token)
            if response.get("rsp_cd") == "IGW40043" and not refreshed:
                stage = "token_refresh"
                token = access_token(args.credentials, force=True)
                refreshed = True
                stage = "quote"
                response = current_quote(sym, token)
            if response.get("rsp_cd") != "00000":
                raise ValueError("NH quote rejected")
            rows.append({"sym": sym, **normalize(response["Output_0"], int(time.time() * 1000))})
        data = {"updated": int(time.time() * 1000), "source": "NH투자증권", "items": rows}
        if args.publish:
            stage = "publish"
            publish(data)
    except Exception as error:
        write_status(False, stage, type(error).__name__)
        if not args.quiet and sys.stdout is not None:
            print("NH quote update failed:", stage, type(error).__name__)
        return 1
    write_status(True, "published" if args.publish else "queried")
    if not args.quiet and sys.stdout is not None:
        print(json.dumps(data, ensure_ascii=True))


if __name__ == "__main__":
    raise SystemExit(main())
