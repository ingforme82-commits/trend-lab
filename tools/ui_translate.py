"""사이트 화면 문구 번역 중계(12/5 운영자 '서버 번역 중계' 선택) — rt_serve 의 GET/POST /tr.

문제: 방문자 브라우저가 구글 무료 번역에 직접 묻는데 한 화면에 번역할 문장이 1,000개 넘어 곧 429(요청 과다)로 막혔다
(운영자 PC: 3분 동안 465번 전부 실패 → 추세 판단·차트 칸 한국어로 남음).
지금: 브라우저 → Oracle(이 모듈) → 구글. 숫자를 뺀 '틀' 단위로 서버에 한 번 번역해 두면 모든 방문자가 같이 쓴다.

- GET /tr?lang=xx : 그 언어로 번역해 둔 틀 전부({원문: 번역}) — 첫 화면에서 한 번 받는다.
- POST /tr {"lang","q":[...]} : 캐시에 있으면 바로, 없으면 시간 예산 안에서 구글로 번역해 돌려준다. 못 한 것은 null(브라우저가 나중에 다시 묻는다).
- 구글 호출은 이 서버의 속보 번역과 같은 IP 한도를 쓰므로 느리게: 호출 간격 1.5초, 시간당 300회(묶음 25문장), 429·403 이면 10분 쉼. 첫 채움 뒤에는 캐시라 호출이 거의 없다.
- 아무 글이나 보내 한도를 쓰지 못하게: 허용 언어만, 한 글 300자, 한 요청 40개, 한 IP 10분에 새 글 2,000개(한 화면 약 1,300개), 언어당 저장 30,000개.
"""
from __future__ import annotations

import html
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

LANGS = {"en": "en", "ja": "ja", "zh-hans": "zh-CN", "zh-hant": "zh-TW", "fr": "fr", "de": "de", "vi": "vi", "id": "id", "ar": "ar"}
GOOGLE = "https://translate.googleapis.com/translate_a/single"
MAX_TEXT, MAX_Q, MAX_STORE = 300, 40, 30000
BATCH_ITEMS, BATCH_URL = 25, 6000
GAP, HOURLY, PAUSE = 1.5, 300, 600
IP_WINDOW, IP_NEW = 600, 2000
DEADLINE = 8.0
WANTED = re.compile(r"[가-힣]|[A-Za-z]{2,}")

_lock = threading.Lock()        # 캐시
_glock = threading.Lock()       # 구글 호출은 한 번에 하나
_cache: dict[str, dict[str, str]] | None = None
_path: Path | None = None
_calls: list[float] = []
_last = 0.0
_pause_until = 0.0
_ip: dict[str, list[float]] = {}
STATS = {"calls": 0, "ok": 0, "shape": 0, "limited": 0, "error": 0, "capped": 0}   # GET /tr?lang=_stats


def _store() -> Path:
    global _path
    if _path is None:
        import keystore
        _path = keystore.state_dir() / "ui_translate.json"
    return _path


def _load() -> dict[str, dict[str, str]]:
    global _cache
    if _cache is None:
        try:
            raw = json.loads(_store().read_text(encoding="utf-8"))
            _cache = {k: dict(v) for k, v in raw.items() if k in LANGS and isinstance(v, dict)}
        except (OSError, ValueError):
            _cache = {}
    return _cache


def _save() -> None:
    p = _store()
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(_load(), ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


def table(lang: str) -> dict:
    if lang == "_stats":
        with _lock:
            sizes = {k: len(v) for k, v in _load().items()}
        return {**STATS, "sizes": sizes, "hour_calls": len([t for t in _calls if time.time() - t < 3600]),
                "paused_s": max(0, int(_pause_until - time.time()))}
    if lang not in LANGS:
        return {}
    with _lock:
        return dict(_load().get(lang, {}))


def _google(sl: str, tl: str, text: str) -> str:
    url = GOOGLE + "?" + urllib.parse.urlencode({"client": "gtx", "sl": sl, "tl": tl, "dt": "t", "q": text})
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    data = json.loads(urllib.request.urlopen(req, timeout=10).read().decode("utf-8"))
    return "".join(part[0] for part in (data[0] or []) if part and isinstance(part[0], str))


def _allowed_call(now: float) -> bool:
    global _calls
    _calls = [t for t in _calls if now - t < 3600]
    return now >= _pause_until and len(_calls) < HOURLY


def _batches(texts: list[str]):
    batch, size = [], 0
    for t in texts:
        extra = len(urllib.parse.quote("\n" + t))
        if batch and (len(batch) >= BATCH_ITEMS or size + extra > BATCH_URL):
            yield batch
            batch, size = [], 0
        batch.append(t)
        size += extra
    if batch:
        yield batch


def _run_batch(sl: str, tl: str, batch: list[str], call=_google) -> dict[str, str]:
    """한 묶음 번역. 줄 수가 안 맞으면 빈 결과(다음에 다시). 자리표 {0}… 가 사라진 번역은 버린다."""
    global _last, _pause_until
    with _glock:
        now = time.time()
        if not _allowed_call(now):
            STATS["capped"] += 1
            return {}
        time.sleep(max(0.0, _last + GAP - now))
        _last = time.time()
        _calls.append(_last)
        STATS["calls"] += 1
        try:
            out = call(sl, tl, "\n".join(batch))
        except urllib.error.HTTPError as e:
            if e.code in (403, 429):
                _pause_until = time.time() + PAUSE
                STATS["limited"] += 1
            else:
                STATS["error"] += 1
            return {}
        except Exception:  # noqa: BLE001
            STATS["error"] += 1
            return {}
    lines = [line.strip() for line in out.split("\n")]
    while len(lines) > len(batch) and lines[-1] == "":
        lines.pop()
    if len(lines) != len(batch):
        STATS["shape"] += 1
        if len(batch) == 1:
            return {}
        half = len(batch) // 2                    # 구글이 줄을 합치거나 나누면 반씩 다시(한 문장까지)
        return {**_run_batch(sl, tl, batch[:half], call), **_run_batch(sl, tl, batch[half:], call)}
    STATS["ok"] += 1
    res = {}
    for src, dst in zip(batch, lines):
        dst = html.unescape(dst)
        if dst and sorted(re.findall(r"\{\d+\}", src)) == sorted(re.findall(r"\{\d+\}", dst)):
            res[src] = dst
    return res


def translate(lang: str, texts: list, ip: str = "", call=_google, deadline: float = DEADLINE) -> list:
    """texts 순서대로 번역(없으면 None)."""
    if lang not in LANGS or not isinstance(texts, list):
        return []
    texts = [t if isinstance(t, str) else "" for t in texts[:MAX_Q]]
    with _lock:
        known = _load().setdefault(lang, {})
        out = [known.get(t) for t in texts]
    misses = list(dict.fromkeys(t for t, o in zip(texts, out) if o is None and 0 < len(t) <= MAX_TEXT and WANTED.search(t)))
    now = time.time()
    seen = [t for t in _ip.get(ip, []) if now - t < IP_WINDOW]
    misses = misses[:max(0, IP_NEW - len(seen))]
    _ip[ip] = seen + [now] * len(misses)
    if len(_ip) > 5000:
        _ip.clear()
    end = now + deadline
    done: dict[str, str] = {}
    for sl in ("ko", "en"):
        group = [t for t in misses if (sl == "ko") == bool(re.search(r"[가-힣]", t))]
        if sl == "en" and lang == "en":
            continue
        for batch in _batches(group):
            if time.time() > end:
                break
            done.update(_run_batch(sl, LANGS[lang], batch, call))
    if done:
        with _lock:
            known = _load().setdefault(lang, {})
            known.update(done)
            while len(known) > MAX_STORE:
                known.pop(next(iter(known)))
            try:
                _save()
            except OSError:
                pass
    return [o if o is not None else done.get(t) for t, o in zip(texts, out)]
