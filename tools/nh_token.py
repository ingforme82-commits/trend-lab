"""Single NH token authority. Consumers never issue or delete tokens.

Only the explicitly provisioned Linux issuer may contact /oauth2/token.
The SDK is used for REST transport, not authentication; its in-process
callbacks are replaced without changing site-packages.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import socket
import sys
import tempfile
import threading
import time
from types import ModuleType
from contextlib import contextmanager
from pathlib import Path

import keystore

ISSUE_GAP = 1800
MIN_TTL = 60
ROOT = Path.home() / ".nhplug"
LOG = Path.home() / "trendlab"
HOST_PIN = ROOT / "issuer-host"
SDK_LOCK = threading.RLock()
SERVED = threading.local()


class TokenError(RuntimeError):
    pass


def _linux() -> None:
    if sys.platform != "linux":
        raise TokenError("NH server only; use Oracle published data")


def _identity() -> tuple[str, str, str]:
    key = (keystore.get("NHPLUG_APP_KEY") or keystore.get("APP_KEY")).strip()
    secret = (keystore.get("NHPLUG_APP_SECRET") or keystore.get("APP_SECRET")).strip()
    url = (keystore.get("NHPLUG_AUTH_URL") or "https://api.nhplug.com:8443").strip().rstrip("/")
    if not key or not secret:
        raise TokenError("NH credentials missing")
    if url not in ("https://api.nhplug.com:8443", "https://api.n2plug.com:8443"):
        raise TokenError("NH auth URL not allowed")
    return key, secret, url


def quote_base() -> str:
    return _identity()[2]


def _scope(key: str, url: str) -> str:
    return hashlib.sha256(f"{key}|{url}".encode()).hexdigest()[:12]


def cache_path() -> Path:
    key, _, url = _identity()
    return ROOT / f"token-{_scope(key, url)}.json"


def _state_path() -> Path:
    return cache_path().with_suffix(".state.json")


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _read(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(value, dict):
            raise ValueError
        return value
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        raise TokenError("NH token state unreadable") from None


def _cached(path: Path, min_ttl: float = MIN_TTL) -> tuple[str, float] | None:
    data = _read(path)
    try:
        token, exp = data["token"], float(data["exp"])
        if isinstance(token, str) and token and math.isfinite(exp) and exp > time.time() + min_ttl:
            return token, exp
    except (KeyError, TypeError, ValueError):
        pass
    return None


def _write(path: Path, data: dict) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=".nh-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump(data, out)
            out.flush()
            os.fsync(out.fileno())
        os.replace(name, path)
        dfd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
    finally:
        Path(name).unlink(missing_ok=True)


@contextmanager
def _locked():
    _linux()
    import fcntl
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = cache_path().with_suffix(".lock")
    fd = os.open(lock, os.O_CREAT | os.O_RDWR, 0o600)
    with os.fdopen(fd, "w") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        yield


def _log(name: str, event: str) -> None:
    LOG.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(LOG / name, os.O_CREAT | os.O_APPEND | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as fh:
        fh.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S%z')} {event}\n")


def read_token() -> tuple[str, float]:
    _linux()
    cached = _cached(cache_path())
    state = _read(_state_path())
    if not cached or state.get("invalid") == _digest(cached[0]):
        raise TokenError("NH shared token missing, expired or rejected")
    return cached


def read_for_credentials(key: str, secret: str, url: str) -> tuple[str, float]:
    """Legacy diagnostic adapters may read only the authorized configured scope."""
    import hmac
    _linux()
    actual_key, actual_secret, actual_url = _identity()
    if (not hmac.compare_digest(key.strip().encode(), actual_key.encode())
            or not hmac.compare_digest(secret.strip().encode(), actual_secret.encode())
            or url.strip().rstrip("/") != actual_url):
        raise TokenError("NH credential scope mismatch")
    return read_token()


def get_token(force: bool = False) -> str:
    if force:
        raise TokenError("NH automatic reissue/replay blocked")
    token, _ = read_token()
    SERVED.token = token
    return token


def reject(token: str) -> None:
    """Record only the rejected generation; never delete or rewrite the cache."""
    with _locked():
        current = _cached(cache_path())
        if not current or current[0] != token:
            return
        state = _read(_state_path())
        if state.get("invalid") == _digest(token):
            return
        state["invalid"] = _digest(token)
        _write(_state_path(), state)
        _log("nh_invalid_token.log", "IGW40043/401 shared generation rejected")


def clear_token() -> None:
    token = getattr(SERVED, "token", None)
    if token:
        reject(token)


def invalid(status: int, body: str) -> bool:
    return status == 401 or "IGW40043" in body or ("token" in body.lower() and "유효하지" in body)


def bind_sdk():
    """Bind all SDK auth aliases without reading a token or issuing one."""
    import nhplug
    from nhplug import NhplugError, auth, client

    def sdk_token(force=False):
        try:
            return get_token(force)
        except TokenError as exc:
            raise NhplugError(str(exc), category="auth", code="NH_SHARED_TOKEN") from None

    with SDK_LOCK:
        # SDK imports by value. Verify transport uses the module globals.
        if isinstance(client, ModuleType):
            code = getattr(client.call, "__code__", None)
            if (code is None or not {"get_token", "clear_token"}.issubset(code.co_names)
                    or getattr(client.call, "__globals__", None) is not client.__dict__):
                raise NhplugError("NH SDK auth bridge incompatible; review upgrade", category="config")
            pager = getattr(client, "paginate", None)
            if (pager is None or "call" not in getattr(getattr(pager, "__code__", None), "co_names", ())
                    or getattr(pager, "__globals__", None) is not client.__dict__):
                raise NhplugError("NH SDK paginate bridge incompatible; review upgrade", category="config")
        auth.get_token = client.get_token = nhplug.get_token = sdk_token
        auth.clear_token = client.clear_token = nhplug.clear_token = clear_token
        nhplug.call = client.call
        if hasattr(client, "paginate"):
            nhplug.paginate = client.paginate
        return client


def sdk_call(path: str, input_0: dict | None = None, *, base_url: str | None = None, **kwargs):
    """Keep SDK HTTP behavior, throttling and metadata. Never replay on auth failure."""
    from nhplug import NhplugError
    with SDK_LOCK:
        client = bind_sdk()
        saved = os.environ.get("NHPLUG_BASE_URL")
        if base_url is not None:
            if base_url != quote_base():
                raise NhplugError("NH quote/auth brand mismatch", category="config")
            os.environ["NHPLUG_BASE_URL"] = base_url
        try:
            client.get_token()  # fail closed before SDK transport, including on Windows
            result = client.call(path, input_0, **kwargs)
            data = result[0] if isinstance(result, tuple) else result
            if isinstance(data, dict) and invalid(200, str(data.get("rsp_cd", "")) + str(data.get("error_code", ""))):
                clear_token()
                raise NhplugError("NH shared token rejected", category="auth", code="IGW40043")
            return result
        finally:
            if base_url is not None:
                if saved is None:
                    os.environ.pop("NHPLUG_BASE_URL", None)
                else:
                    os.environ["NHPLUG_BASE_URL"] = saved


def sdk_paginate(path: str, input_0: dict | None = None, *, max_pages: int = 30,
                 timeout: int = 10):
    """Read-only pagination via the same token guard, never SDK's raw paginate."""
    if "/inquiry/" not in path:
        raise TokenError("NH pagination is inquiry-only")
    cts = cts_flag = None
    seen = set()
    for _ in range(max_pages):
        data, meta = sdk_call(path, input_0, cts=cts, cts_flag=cts_flag,
                              timeout=timeout, want_meta=True)
        yield data
        if not meta.has_next or meta.cts in seen:
            break
        seen.add(meta.cts)
        cts, cts_flag = meta.cts, meta.cts_flag


def _issuer_allowed() -> None:
    _linux()
    try:
        pinned = HOST_PIN.read_text(encoding="utf-8").strip()
    except OSError:
        raise TokenError("NH issuer host not provisioned") from None
    if pinned != socket.gethostname():
        raise TokenError("NH issuer host mismatch")


def _issue_http(key: str, secret: str, url: str) -> tuple[str, float]:
    import requests
    start = time.time()
    try:
        response = requests.post(url + "/oauth2/token", params={
            "appkey": key, "appsecretkey": secret, "grant_type": "client_credentials", "scope": "oob"},
            headers={"content-type": "application/x-www-form-urlencoded"}, timeout=10, allow_redirects=False)
        if response.status_code != 200:
            raise TokenError("NH issuance rejected")
        data = response.json()
        token, ttl = data["access_token"], float(data["expires_in"])
        if not isinstance(token, str) or not token or not math.isfinite(ttl) or ttl <= MIN_TTL:
            raise ValueError
        return token, start + ttl
    except Exception:
        # No request URL, response body, secret, or bearer in logs/exception.
        raise TokenError("NH issuance failed; cooldown retained") from None


def issue(*, scheduled: bool = False) -> str:
    _issuer_allowed()
    with _locked():
        path, state_path = cache_path(), _state_path()
        state = _read(state_path)
        # Both cron modes share the same policy: never replace a live generation.
        cached = _cached(path, min_ttl=0)
        now = time.time()
        if cached and state.get("invalid") != _digest(cached[0]):
            return "valid: skipped"
        # Persist before contacting NH; crash/timeouts must not permit repeated issuance.
        last = float(state.get("last_attempt", 0))
        # Honor the previous operator's issuance log during migration/cutover.
        legacy_log = LOG / "nh_token_issue.log"
        if legacy_log.exists():
            last = max(last, legacy_log.stat().st_mtime)
        if not math.isfinite(last) or now - last < ISSUE_GAP:
            return "cooldown: skipped"
        state["last_attempt"] = now
        _write(state_path, state)
        _log("nh_token_issue.log", "attempt")
        token, exp = _issue_http(*_identity())
        _write(path, {"token": token, "exp": exp})
        state.pop("invalid", None)
        _write(state_path, state)
        _log("nh_token_issue.log", "success")
        return "issued"


def _probe(token: str, url: str) -> bool | None:
    import requests
    try:
        r = requests.post(url + "/gbstock/quote/v1/current",
                          headers={"authorization": "Bearer " + token, "content-type": "application/json; charset=UTF-8"},
                          json={"Input_0": {"iem_cd": "SOXL"}}, timeout=5, allow_redirects=False)
        if invalid(r.status_code, r.text):
            return False
        return True if r.status_code == 200 and r.json().get("rsp_cd") == "00000" else None
    except Exception:
        return None


def migrate(*, include_own: bool = False) -> str:
    """One-time adoption of verified legacy cache; never issues a token."""
    _issuer_allowed()
    with _locked():
        key, _, url = _identity()
        path = cache_path()
        candidates = [path, ROOT / f"token-{_scope(key + chr(13), url)}.json"]
        found = []
        for p in candidates:
            value = _cached(p)
            if value:
                found.append((p.stat().st_mtime, value))
        if include_own:
            own = Path.home() / ".cache" / "trl-nh-quotes-token.json"
            data = _read(own)
            if data and isinstance(data.get("token"), str) and float(data.get("expires", 0)) > time.time() + min_ttl:
                found.append((own.stat().st_mtime, (data["token"], float(data["expires"]))))
        seen = set()
        for _, (token, exp) in sorted(found, reverse=True):
            if token in seen:
                continue
            seen.add(token)
            status = _probe(token, url)
            if status is None:
                raise TokenError("NH migration probe inconclusive; unchanged")
            if status:
                state = _read(_state_path())
                state["last_attempt"] = time.time()  # conservative cutover cooldown
                state.pop("invalid", None)
                _write(_state_path(), state)
                if _cached(path) != (token, exp):
                    _write(path, {"token": token, "exp": exp})
                _log("nh_token_issue.log", "migration adopted existing token")
                return "adopted"
        raise TokenError("No verified legacy token; migration stopped")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["status", "scheduled", "recover", "migrate"])
    parser.add_argument("--include-own", action="store_true")
    a = parser.parse_args()
    try:
        if a.action == "status":
            _, exp = read_token()
            print(f"NH cache valid: remaining seconds={int(exp-time.time())}")
        elif a.action == "migrate":
            print(migrate(include_own=a.include_own))
        else:
            print(issue(scheduled=a.action == "scheduled"))
        return 0
    except (TokenError, OSError, ValueError, TypeError):
        print("NH token unavailable; check server status/cooldown (no secrets)", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
