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


OWN_TOKEN = Path.home() / ".cache" / "trl-nh-quotes-token.json"      # 12/22 전까지 쓰던 자체 토큰 파일(공유 토큰의 사본으로만 둔다)
_served = {"token": None, "until": 0.0}                            # 이 프로세스가 마지막으로 내준 토큰


def _nh_auth(path):
    """모의 자동매매와 같은 토큰 파일(~/.nhplug/token-*.json)을 다루는 nhplug.auth. 키는 환경변수로만 넘긴다."""
    try:
        from nhplug import auth
    except ImportError:
        import nhfut
        for p in nhfut._nhplug_paths():
            if str(p) not in sys.path:
                sys.path.append(str(p))
        from nhplug import auth
    if not (os.environ.get("NHPLUG_APP_KEY") and os.environ.get("NHPLUG_APP_SECRET")):
        keys = credentials(path)
        os.environ["NHPLUG_APP_KEY"], os.environ["NHPLUG_APP_SECRET"] = keys["key"], keys["secret"]
    return auth


def _alive(token):
    """토큰이 살아 있나(현재가 조회 1건). True / False(무효 확인) / None(통신 오류 등 — 모름)."""
    try:
        code = current_quote("SOXL", token).get("rsp_cd")
    except Exception:  # noqa: BLE001
        return None
    return True if code == "00000" else False if code == "IGW40043" else None


def _write_own(token, exp):
    try:
        OWN_TOKEN.parent.mkdir(parents=True, exist_ok=True)
        temp = OWN_TOKEN.with_suffix(".tmp")
        temp.write_text(json.dumps({"token": token, "expires": exp}), encoding="utf-8")
        os.chmod(temp, 0o600)
        temp.replace(OWN_TOKEN)
    except OSError:
        pass


def _pick_token(auth):
    """공유 파일 토큰을 고른다. 옛 자체 파일과 다르면 살아 있는 쪽으로 두 파일을 맞춘다.

    NH는 먼저 받은 토큰이 살아 있으면 새 토큰을 약 1분 만에 끊는다(12/20 확인) → 공유 토큰이 죽고 자체 토큰만
    살아 있으면 그 토큰을 공유 파일로 옮긴다. 자체 파일은 지우지 않는다: 옛 코드를 메모리에 든 상주 프로세스가
    파일이 없으면 새로 발급하기 때문이다. 통신 오류로 모르면 아무 파일도 바꾸지 않는다."""
    shared = auth._read_file_cache()
    try:
        saved = json.loads(OWN_TOKEN.read_text(encoding="utf-8"))
        own = (saved["token"], float(saved["expires"]))
    except (OSError, ValueError, KeyError, TypeError):
        own = None
    if not own or (shared and shared[0] == own[0]):
        return shared[0] if shared else None
    if own[1] <= time.time() + 120:
        if shared:
            _write_own(*shared)
        return shared[0] if shared else None
    state = _alive(shared[0]) if shared else False
    if state:
        _write_own(*shared)
    if state is not False:
        return shared[0]
    state = _alive(own[0])
    if state:
        auth._write_file_cache(*own)
        try:
            os.chmod(auth.cache_path(), 0o600)
        except OSError:
            pass
    if state is not False:
        return own[0]
    return shared[0] if shared else None


def access_token(path, force=False):
    """NH 토큰 — 공유 파일을 읽기만 한다. 여기서는 절대 새로 발급하지 않는다(12/22 운영자 승인).

    같은 앱키로 따로 발급하면 모의 자동매매 토큰과 서로 끊는다(12/22 국내 손절·종가 판정이 멈춘 원인으로 봄).
    발급은 nhplug(서버 정시 발급·30분 규칙) 한 곳. force = 방금 준 토큰이 거부됨 → 그사이 바뀐 공유 토큰이 있을 때만 돌려준다."""
    if not force and _served["token"] and time.time() < _served["until"]:
        return _served["token"]
    token = _pick_token(_nh_auth(path))
    if not token:
        raise RuntimeError("NH shared token missing")
    if force and token == _served["token"]:
        _served["until"] = 0.0
        raise RuntimeError("NH shared token rejected")
    _served.update(token=token, until=time.time() + 30)      # 종목마다 확인 조회가 늘지 않게 30초만 기억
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
