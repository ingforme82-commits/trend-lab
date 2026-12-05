"""번역표 자동 채우기 — scan_missing 이 찾은 한국어 문구를 9개 언어로 기계 번역해 i18n-ui.js 에 넣는다 (12/5 운영자 "추가되는 것들도 항상 연동").

  python tools/i18n/scan_missing.py --out /tmp/missing.tsv
  python tools/i18n/autofill.py /tmp/missing.tsv            # 빠진 언어만 채움(사람이 넣은 번역은 절대 덮어쓰지 않음)
  python tools/i18n/autofill.py /tmp/missing.tsv --dry-run  # 무엇을 넣을지 개수만

- 번역은 사이트가 화면에서 쓰던 것과 같은 구글 번역(gtx)을 미리 받아 두는 것 — 화면에서 요청이 몰려 막혀도(429) 한국어가 남지 않게.
- {0}·{w} 같은 자리표시가 번역 뒤에도 그대로 있는지 확인하고, 다르면 그 언어는 넣지 않는다(틀린 숫자 자리 방지).
- 기계 번역으로 넣은 항목은 "_mt": 1 표시. 사람이 고치면 그 표시만 지우면 된다.
- GitHub Actions(i18n-sync)가 main 변경 때와 매일 한 번 돌린다. 키·토큰 필요 없음.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
UI_FILE = ROOT / "i18n-ui.js"
LANGS = {"en": "en", "ja": "ja", "zh-hans": "zh-CN", "zh-hant": "zh-TW", "fr": "fr", "de": "de", "vi": "vi", "id": "id", "ar": "ar"}
ORDER = sorted(LANGS)                                   # 실행마다 빠진 게 많은 언어부터(아래 main 에서 다시 정렬)
PH = re.compile(r"\{(?:\d+|w)\}")
SEP = "\n"
BATCH_CHARS = 1500
FAILS = 0


def load() -> tuple[str, dict]:
    src = UI_FILE.read_text(encoding="utf-8")
    body = src.split("window.TRL_UI = ", 1)[1].split(";\nwindow.TRL_WEEK", 1)[0]
    return src, json.loads(body)


def save(src: str, ui: dict) -> None:
    head, rest = src.split("window.TRL_UI = ", 1)
    tail = rest.split(";\nwindow.TRL_WEEK", 1)[1]
    UI_FILE.write_text(head + "window.TRL_UI = " + json.dumps(ui, ensure_ascii=False, indent=0) + ";\nwindow.TRL_WEEK" + tail, encoding="utf-8")


def protect(s: str) -> tuple[str, list[str]]:
    toks: list[str] = []
    def sub(m):
        toks.append(m.group(0))
        return f"[{len(toks) - 1}]"
    return PH.sub(sub, s), toks


def restore(s: str, toks: list[str]) -> str:
    return re.sub(r"\[\s*(\d+)\s*\]", lambda m: toks[int(m.group(1))] if int(m.group(1)) < len(toks) else m.group(0), s)


def gtx(text: str, tl: str) -> str:
    q = urllib.parse.urlencode({"client": "gtx", "sl": "ko", "tl": tl, "dt": "t", "q": text})
    global FAILS
    if FAILS >= 6:                                         # 12/5 Actions 첫 실행이 25분 넘게 걸림 → 연속 실패면 바로 포기(다음 실행 때 이어서)
        raise RuntimeError("번역 서버 응답 없음")
    for wait in (0, 2):
        time.sleep(wait)
        try:
            with urllib.request.urlopen(urllib.request.Request("https://translate.googleapis.com/translate_a/single?" + q,
                                                               headers={"User-Agent": "Mozilla/5.0"}), timeout=20) as r:
                j = json.loads(r.read())
            FAILS = 0
            return "".join(seg[0] for seg in j[0] if seg and seg[0])
        except Exception:  # noqa: BLE001
            continue
    FAILS += 1
    raise RuntimeError("번역 요청 실패")


RELAY = os.environ.get("TRL_RELAY", "").rstrip("/")     # 12/5: Oracle 번역 중계(/tr, 코덱스 0d19c71) — Actions IP 는 구글이 바로 막아서 중계로 받는다


def relay_all(keys: list[str], lang: str) -> dict[str, str]:
    """Oracle /tr 에 40개씩 묻는다(서버가 구글 호출 간격·시간당 한도를 지킴). 못 받은 건 다음 실행 때 다시."""
    out: dict[str, str] = {}
    prot = {k: protect(k) for k in keys if len(protect(k)[0]) <= 300}
    todo = list(prot)
    for _ in range(12):                                   # 요청마다 서버가 8초 안에 되는 만큼만 번역 → 여러 번 돈다
        if not todo:
            break
        before = len(out)
        for i in range(0, len(todo), 40):
            part = todo[i:i + 40]
            body = json.dumps({"lang": lang, "q": [prot[k][0] for k in part]}).encode()
            try:
                req = urllib.request.Request(RELAY + "/tr", body, {"Content-Type": "application/json", "Origin": "https://trlab.net",
                                                                   "User-Agent": "trl-i18n-sync"}, method="POST")
                with urllib.request.urlopen(req, timeout=30) as r:
                    got = json.loads(r.read()).get("t") or []
            except Exception:  # noqa: BLE001
                got = []
            for k, v in zip(part, got):
                if isinstance(v, str) and v.strip():
                    t = restore(v.strip(), prot[k][1])
                    if sorted(PH.findall(t)) == sorted(PH.findall(k)):
                        out[k] = t
            time.sleep(1.0)
        todo = [k for k in todo if k not in out]
        if len(out) == before:
            time.sleep(20)
    return out


def translate_all(keys: list[str], tl: str) -> dict[str, str]:
    out: dict[str, str] = {}
    prot = [protect(k) for k in keys]
    i = 0
    while i < len(keys):
        j, size = i, 0
        while j < len(keys) and (j == i or size + len(prot[j][0]) < BATCH_CHARS):
            size += len(prot[j][0]) + 1
            j += 1
        chunk = [prot[n][0].replace("\n", " ") for n in range(i, j)]
        try:
            res = gtx(SEP.join(chunk), tl).split(SEP)
        except RuntimeError:
            res = []
        if len(res) != len(chunk):                     # 줄 수가 어긋나면 하나씩
            res = []
            for c in chunk:
                if FAILS >= 6:
                    res.append("")
                    continue
                try:
                    res.append(gtx(c, tl))
                except RuntimeError:
                    res.append("")
                time.sleep(0.25)
        for n, r in zip(range(i, j), res):
            t = restore(r.strip(), prot[n][1])
            if t and sorted(PH.findall(t)) == sorted(PH.findall(keys[n])):
                out[keys[n]] = t
        i = j
        time.sleep(0.4)
    return out


PENDING = ROOT / "tools" / "i18n" / "pending.json"   # 9개 언어가 다 모이기 전 중간 저장(다음 실행이 이어서) — 번역표에는 다 모인 것만 올린다


def good(k: str, v: str) -> bool:
    return bool(v) and not re.search(r"[가-힣]", v) and sorted(PH.findall(v)) == sorted(PH.findall(k))


def promote(ui: dict, pend: dict) -> int:
    """9개 언어가 다 모이고 자리표·한글 검사를 통과한 항목만 번역표로 옮긴다(tests/test_i18n_ui 기준과 같음)."""
    n = 0
    for k in list(pend):
        e = pend[k]
        have = ui.get(k, {})
        merged = {L: have.get(L) or e.get(L) for L in LANGS}
        if all(good(k, v or "") for v in merged.values()):
            ui[k] = {**({"_mt": 1} if k not in ui else {}), **have, **{L: v for L, v in merged.items() if L not in have}}
            del pend[k]
            n += 1
    return n


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    dry = "--dry-run" in sys.argv
    if not args:
        sys.exit(__doc__)
    keys = []
    for line in Path(args[0]).read_text(encoding="utf-8").splitlines():
        k = line.split("\t", 1)[0].strip()
        if k and re.search(r"[가-힣]", k) and len(k) <= 600:
            keys.append(k)
    src, ui = load()
    try:
        pend = json.loads(PENDING.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pend = {}
    pend = {k: v for k, v in pend.items() if k in keys and k not in ui}        # 화면에서 사라진 문구는 버린다
    need = {L: [k for k in keys if L not in ui.get(k, {}) and not good(k, pend.get(k, {}).get(L, ""))] for L in LANGS}
    print("채울 항목:", {L: len(v) for L, v in need.items()}, flush=True)
    if dry:
        return

    def flush() -> None:
        nonlocal src
        moved = promote(ui, pend)
        save(src, ui)
        src, _ = load()
        PENDING.write_text(json.dumps(pend, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")
        print(f"    번역표로 옮김 {moved} · 대기 {len(pend)}", flush=True)

    try:                                                   # 12/5: 중계의 zh-TW 결과가 간체로 와서 → 번체는 간체를 OpenCC(대만식)로 바꾼다
        import opencc
        to_tw = opencc.OpenCC("s2twp").convert
    except Exception:  # noqa: BLE001
        to_tw = None

    def fill_hant() -> None:
        if to_tw:
            for e in pend.values():
                if e.get("zh-hans"):
                    e["zh-hant"] = to_tw(e["zh-hans"])

    fill_hant()
    for L, tl in sorted(LANGS.items(), key=lambda kv: -len(need[kv[0]])):
        if L == "zh-hant" and to_tw:
            continue
        if not need[L]:
            continue
        got = relay_all(need[L], L) if RELAY else {}
        rest = [k for k in need[L] if k not in got]
        if rest and FAILS < 6:
            got.update(translate_all(rest, tl))
        for k, v in got.items():
            if good(k, v):
                pend.setdefault(k, {})[L] = v
        print(f"  {L}: {len(got)}/{len(need[L])}", flush=True)
        fill_hant()
        flush()
    flush()


if __name__ == "__main__":
    main()
