"""넥장(NXT) 프리·애프터 실시간 — 08:00 정각부터 약 2초마다. 조회 전용. 2026-12-30 운영자 "8시 시작하면 바로 업데이트 · 프리장부터 실시간으로".

웹소켓은 키당 3종목뿐이라 나머지(SK스퀘어·삼성전기·삼성생명·삼성물산 …)는 속보 갱신(약 2분)을 기다려야 했다.
- 한투 '주식현재가 체결'(FHKST01010300, 시장 NX): S7 7종목의 마지막 체결가·체결 시각. 오늘 시가·고가·저가는 현재가(FHKST01010100, NX).
- 한투가 막히거나 늦으면 공개 NXT 시세(한 번에 최대 20종목)로 채운다. 공개 시세의 시각은 '응답한 순간'이라 실제 체결 시각이 있는
  한투 값을 먼저 쓰고, 한투 값이 10초 넘게 안 오면 공개 시세로 바꾼다.
- 한투 체결 응답에는 날짜가 없다 → 오늘 거래일인지 공개 시세 날짜로 확인된 뒤에만 쓴다(휴장일에 전날 체결을 오늘 값으로 쓰지 않게).
- kis.get() 은 접속 실패 한 번에 한투 전체를 10분 쉬게 하므로 여기서는 쓰지 않는다. 이 모듈의 실패는 이 모듈만 잠시 쉰다.
- 결과: 저장소 밖 rt_nx.json → rt_serve /rt 의 'nx'. 키·토큰은 쓰지 않는다. rt_kis.py 가 스레드로 돌린다.
"""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import daily_q  # noqa: E402
import keystore  # noqa: E402

KST = timezone(timedelta(hours=9))
OUT = keystore.state_dir() / "rt_nx.json"
CONF = Path(__file__).resolve().parents[1] / "data" / "channels.json"
CYCLE = 2.0
Q = "/uapi/domestic-stock/v1/quotations/"
WINDOW = {"프리": ("080000", "085000"), "애프터": ("154000", "200000")}


def codes() -> tuple[list[str], list[str]]:
    """(한투로 볼 S7, 공개 시세로 함께 볼 전체 — 최대 20)."""
    from s7 import S7
    core, more = list(S7), []
    try:
        for g in json.loads(CONF.read_text(encoding="utf-8"))["groups"]:
            if g.get("cc") == "kr":
                more += [i[0] for i in g["items"] if re.fullmatch(r"[0-9][0-9A-Z]{5}", str(i[0]))]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return core, list(dict.fromkeys(core + more))[:20]


class Limit(Exception):
    """초당 요청 한도."""


def kis_get(tr: str, path: str, code: str) -> dict:
    import kis
    if kis._down():
        raise OSError("한투 쉬는 중")
    tok, ks = kis._token(), kis._keys()
    if not (tok and ks):
        raise OSError("한투 키·토큰 없음")
    u = kis.BASE + Q + path + "?" + urllib.parse.urlencode({"FID_COND_MRKT_DIV_CODE": "NX", "FID_INPUT_ISCD": code})
    head = {"content-type": "application/json; charset=utf-8", "authorization": "Bearer " + tok, "appkey": ks[0],
            "appsecret": ks[1], "tr_id": tr, "custtype": "P"}
    try:
        j = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=head), timeout=3).read())
    except urllib.error.HTTPError as e:
        if "EGW00201" in e.read().decode("utf-8", "replace"):
            raise Limit from None
        raise OSError(f"HTTP {e.code}") from None
    if j.get("rt_cd") != "0":
        raise OSError(str(j.get("msg_cd") or "응답 오류"))
    return j


def parse_ccnl(j: dict, now: datetime, session: str) -> dict | None:
    """체결 목록 → 이번 세션 시간 안의 가장 최근 체결. 미래 시각(=전날 체결)·세션 밖은 버린다."""
    lo, hi = WINDOW[session]
    clock, best = now.strftime("%H%M%S"), None
    for r in j.get("output") or []:
        t = str(r.get("stck_cntg_hour") or "")
        px = daily_q._num(r.get("stck_prpr"))
        if re.fullmatch(r"[0-9]{6}", t) and lo <= t <= min(hi, clock) and 0 < px < float("inf") and (best is None or t > best[0]):
            best = (t, px)
    if not best:
        return None
    at = datetime.strptime(now.strftime("%Y%m%d") + best[0], "%Y%m%d%H%M%S").replace(tzinfo=KST)
    return {"px": best[1], "at": int(at.timestamp() * 1000)}


def parse_ohlc(j: dict, px: float) -> list[float] | None:
    o = j.get("output") or {}
    v = [daily_q._num(o.get(k)) for k in ("stck_oprc", "stck_hgpr", "stck_lwpr")]
    if not all(0 < x < float("inf") for x in v):
        return None
    hi, lo = max(v[1], px), min(v[2], px)
    return [v[0], hi, lo] if lo <= v[0] <= hi else None


def parse_public(rows: list, now: datetime, session: str) -> dict[str, dict]:
    """공개 NXT 시세 → 오늘·이번 세션 체결만."""
    from krx import _parse
    lo, hi = WINDOW[session]
    out = {}
    for row in rows or []:
        try:
            p = _parse(row)
        except (ValueError, TypeError):
            continue
        if not p or not p["at"] or p["at"] > now.timestamp() * 1000 + 60000:
            continue
        at = datetime.fromtimestamp(p["at"] / 1000, KST)
        if at.date() == now.date() and lo <= at.strftime("%H%M%S") <= hi:
            out[str(row.get("itemCode"))] = {"px": p["px"], "at": min(p["at"], int(now.timestamp() * 1000)), "open": row.get("marketStatus") == "OPEN"}
    return out


def public(all_codes: list[str], now: datetime, session: str) -> dict[str, dict]:
    from krx import BASE
    u = f"{BASE}/NXT/stock/{','.join(all_codes)}"
    j = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=daily_q.UA), timeout=4).read())
    return parse_public(j.get("datas"), now, session)


class Poller:
    def __init__(self, kis=kis_get, pub=public, ref=None):
        self.kis, self.pub, self.ref = kis, pub, ref or self._ref
        self.key = None
        self.refs: dict[str, tuple[float, tuple | None]] = {}
        self.kis_rest = 0.0
        self.gap = CYCLE
        self.stat = {"한투": [0, 0], "공개 NXT": [0, 0]}

    def _reset(self, key):
        self.key, self.q, self.ohlc, self.ohlc_at, self.day_ok, self.refs = key, {}, {}, {}, False, {}
        self.kis_at: dict[str, float] = {}                    # 한투에서 마지막으로 값을 받은 때

    @staticmethod
    def _ref(code, now, session):
        if session == "애프터" and code in daily_q.NX_REST_CODES:
            return daily_q.nx_krx_close(code, now)
        return daily_q._krx_ref(code, now, session)

    def _get_ref(self, code, now, session):
        hit = self.refs.get(code)
        if not hit or (hit[1] is None and time.time() - hit[0] > 30):
            try:
                hit = (time.time(), self.ref(code, now, session))
            except Exception:  # noqa: BLE001
                hit = (time.time(), None)
            self.refs[code] = hit
        return hit[1]

    def _take(self, code, v, kis=False):
        if kis:
            self.kis_at[code] = time.time()
        elif time.time() - self.kis_at.get(code, 0) <= 10:
            return
        self.q[code] = {"px": v["px"], "at": v["at"]}

    def step(self, now: datetime) -> dict | None:
        """한 바퀴. 세션 밖이면 None."""
        session = daily_q.nx_session(now)
        if not session or (session == "애프터" and now.hour * 100 + now.minute < 1540):
            return None
        if self.key != (now.date(), session):
            self._reset((now.date(), session))
        core, every = codes()
        try:
            got = self.pub(every, now, session)
            self.stat["공개 NXT"][0] += 1
            if any(v.get("open") for v in got.values()):
                self.day_ok = True                          # 오늘 날짜가 찍힌 체결 = 오늘은 거래일
            for c, v in got.items():
                self._take(c, v)
        except Exception:  # noqa: BLE001
            self.stat["공개 NXT"][1] += 1
        if self.day_ok and time.time() >= self.kis_rest:
            try:
                for c in core:
                    v = parse_ccnl(self.kis("FHKST01010300", "inquire-ccnl", c), now, session)
                    if v:
                        self._take(c, v, kis=True)
                    self.stat["한투"][0] += 1
                    time.sleep(0.08)
                self.gap = max(CYCLE, self.gap - 0.5)
                # 시가·고가·저가: 아직 없는 종목 먼저, 그다음 오래된 순으로 하나씩(프리장 오늘 봉용)
                if session == "프리":
                    todo = [c for c in core if c in self.q]
                    first = [c for c in todo if c not in self.ohlc]
                    for c in first or sorted(todo, key=lambda x: self.ohlc_at.get(x, 0))[:1]:
                        v = parse_ohlc(self.kis("FHKST01010100", "inquire-price", c), self.q[c]["px"])
                        self.ohlc_at[c] = time.time()
                        if v:
                            self.ohlc[c] = v
                        time.sleep(0.08)
            except Limit:
                self.stat["한투"][1] += 1
                self.gap = min(10.0, self.gap * 2)            # 초당 한도 → 다른 한투 조회를 방해하지 않게 간격을 늘린다
            except Exception:  # noqa: BLE001
                self.stat["한투"][1] += 1
                self.kis_rest = time.time() + 20
        out = {}
        for c, v in self.q.items():
            r = {**v, "session": session}
            ref = self._get_ref(c, now, session)
            if ref and ref[0] > 0:
                r.update(ref=ref[0], ref_day=ref[1], chg=round((v["px"] / ref[0] - 1) * 100, 2))
            if c in self.ohlc:
                o, h, l = self.ohlc[c]
                r["ohlc"] = [o, max(h, v["px"]), min(l, v["px"]), v["px"]]
            out[c] = r
        return {"at": int(time.time() * 1000), "day": now.date().isoformat(), "session": session, "q": out}


def save(d: dict) -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    tmp.replace(OUT)


def read(now_ms: float | None = None, max_age: float = 20000) -> dict | None:
    """rt_serve 용: 20초 안에 갱신된 값만."""
    try:
        d = json.loads(OUT.read_text(encoding="utf-8"))
        return d if 0 <= (now_ms or time.time() * 1000) - d["at"] + 1000 <= max_age + 1000 else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def loop() -> None:
    import srcscore
    p, reported = Poller(), time.time()
    while True:
        t = time.time()
        try:
            d = p.step(datetime.now(KST))
            if d:
                save(d)
            if t - reported >= 30:                            # 출처 점수판(그룹 'nx')에 30초마다 한 번 — 사이트 자료에서 원격 확인용
                reported = t
                for name, (ok, bad) in p.stat.items():
                    if ok or bad:
                        srcscore.record("nx", name, ok > bad)
                    p.stat[name] = [0, 0]
        except Exception as e:  # noqa: BLE001
            print(f"  넥장 조회 오류: {type(e).__name__}", flush=True)
            d = None
        if d:
            time.sleep(max(0.3, p.gap - (time.time() - t)))
        else:                                                 # 세션 밖: 다음 정각에 늦지 않게 1초마다 시계만 본다(외부 조회 없음)
            time.sleep(1.0)
