"""투자자별 순매수 '집계 범위' 점검 — KRX만 / NXT만 / 통합(KRX+NXT)을 증권사별로 받을 수 있는지 (조회만, 키 출력 없음)

12/5 운영자: TRL 국내 수급(NH, KRX만)과 증권사 앱 숫자가 다르다 → NH 말고 한투·키움·LS 에서도
넥스트레이드 포함 수치를 받을 수 있는지 Oracle 에서 확인.

  python3 tools/flow_scope_check.py               # 직전 거래일
  python3 tools/flow_scope_check.py 20261204      # 날짜 지정
  python3 tools/flow_scope_check.py --raw         # 응답 첫 줄 필드를 더 길게(키·토큰은 원래 응답에 없음)
  키움은 등록한 IP(노트북)에서만 열린다 → PC: python tools\flow_scope_check.py 20261204

증권사마다 '거래소 구분' 파라미터 이름이 다르고 문서가 자주 바뀌어서, 알려진 후보 값을 하나씩 넣어 보고
성공 여부·메시지·코스피 외국인/기관 값으로 보이는 필드를 그대로 보여 준다. 판정은 사람이 표를 보고 한다.
주문·계좌 API 는 부르지 않는다(각 모듈의 차단 규칙 그대로). 실패해도 다음 증권사로 넘어간다.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import keystore  # noqa: E402

KST = timezone(timedelta(hours=9))
RAW = "--raw" in sys.argv
WIDTH = 900 if RAW else 260


def last_day() -> str:
    d = datetime.now(KST)
    if d.hour < 18:
        d -= timedelta(days=1)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d.strftime("%Y%m%d")


DAY = next((a for a in sys.argv[1:] if a.isdigit() and len(a) == 8), None) or last_day()
FIELDS = ("frgn", "orgn", "org", "for", "frg", "inst", "invr", "prsn", "ntby", "netprps", "sum")


def pick(row: dict) -> str:
    """외국인·기관·개인·순매수로 보이는 필드만 골라 짧게. 금액 필드(pbmn·amt)가 있으면 그것만(12/5: 한투가 수량을 먼저 보여 줘 금액이 잘렸다)."""
    keep = {k: v for k, v in row.items() if any(f in k.lower() for f in FIELDS)}
    money = {k: v for k, v in keep.items() if any(m in k.lower() for m in ("pbmn", "amt", "_val"))}
    keep = money or keep
    return json.dumps(keep or row, ensure_ascii=False)[:WIDTH]


def show(broker: str, scope: str, ok: bool, msg: str, row: dict | None) -> None:
    mark = "✅" if ok and row else ("⚠" if ok else "❌")
    print(f"{mark} {broker:<5} {scope:<22} {msg[:70]}")
    if row:
        print(f"      {pick(row)}")


# ── NH: tradingStatus(이미 TRL이 KRX로 쓰는 것) — market_cd 후보 ─────────────
def nh() -> None:
    try:
        import nh_quotes
        keyfile = next((p for p in (Path.home() / ".nhplug" / ".env", keystore.keys_file()) if p and p.is_file()), None)
        token = nh_quotes.access_token(keyfile) if keyfile else None
    except Exception as e:  # noqa: BLE001
        return show("NH", "-", False, f"토큰 실패 {type(e).__name__}", None)
    if not token:
        return show("NH", "-", False, "키 없음", None)
    for cd in ("KRX", "NXT", "UN", "SOR", "ALL"):
        try:
            r = nh_quotes.request("/krfuture/quote/v1/tradingStatus", {"Input_0": {
                "market_cd": cd, "mrkt_cls_code": "1", "cycle_cls_code": "2", "opt_cls_code": "1", "cnt": "2"}}, token)
            rows = r.get("Output_0") or []
            show("NH", f"market_cd={cd}", r.get("rsp_cd") == "00000", f"{r.get('rsp_cd')} {r.get('rsp_msg', '')}", rows[0] if rows else None)
        except Exception as e:  # noqa: BLE001
            show("NH", f"market_cd={cd}", False, f"{type(e).__name__}: {str(e)[:60]}", None)


# 공통: 모듈의 토큰만 빌리고 요청은 여기서 직접 — 모듈 call()/get() 은 실패 시 '10분 쉬기'를 걸어
#       Oracle 실시간 수집까지 멈출 수 있어서 쓰지 않는다(점검 요청 실패가 운영에 번지지 않게).
import urllib.error  # noqa: E402
import urllib.parse  # noqa: E402
import urllib.request  # noqa: E402


def _http(req) -> tuple[int, dict | str]:
    try:
        r = urllib.request.urlopen(req, timeout=10)
        return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(body)
        except ValueError:
            return e.code, body[:200]
    except Exception as e:  # noqa: BLE001
        return 0, f"{type(e).__name__}: {str(e)[:80]}"


def _rows(j) -> list:
    if not isinstance(j, dict):
        return []
    for v in j.values():
        if isinstance(v, list) and v and isinstance(v[0], dict):
            return v
    for k, v in j.items():
        if isinstance(v, dict) and k.lower().startswith(("output", "t1601outblock")):
            return [v]
    return []


# ── 한투: 시장별 투자자매매동향(일별) FHPTJ04040000 — 시장 구분 후보 ───────────
def kis() -> None:
    try:
        import kis as K
        tok, ks = K._token(), K._keys()
    except Exception as e:  # noqa: BLE001
        return show("한투", "-", False, f"모듈·토큰 {type(e).__name__}", None)
    if not (tok and ks):
        return show("한투", "-", False, "키 없음 또는 토큰 실패", None)
    path = "/uapi/domestic-stock/v1/quotations/inquire-investor-daily-by-market"
    hd = {"content-type": "application/json; charset=utf-8", "authorization": "Bearer " + tok, "appkey": ks[0], "appsecret": ks[1],
          "tr_id": "FHPTJ04040000", "custtype": "P"}
    for div, label in (("U", "U(업종·기본)"), ("J", "J(KRX)"), ("NX", "NX(NXT)"), ("UN", "UN(통합)")):
        q = {"FID_COND_MRKT_DIV_CODE": div, "FID_INPUT_ISCD": "0001", "FID_INPUT_DATE_1": DAY,
             "FID_INPUT_ISCD_1": "KSP", "FID_INPUT_DATE_2": DAY, "FID_INPUT_ISCD_2": "0001"}
        code, j = _http(urllib.request.Request(K.BASE + path + "?" + urllib.parse.urlencode(q), headers=hd))
        rows = _rows(j)
        msg = f"HTTP {code} " + (f"{j.get('rt_cd')} {j.get('msg_cd', '')} {j.get('msg1', '')}" if isinstance(j, dict) else str(j))
        show("한투", label, isinstance(j, dict) and j.get("rt_cd") == "0", msg, rows[0] if rows else None)


# ── 키움: 업종별 투자자 순매수 ka10051 — 거래소 구분 stex_tp(1 KRX · 2 NXT · 3 통합) ─
def kiwoom() -> None:
    try:
        import kiwoom as W
        tok = W._token()
    except Exception as e:  # noqa: BLE001
        return show("키움", "-", False, f"모듈·토큰 {type(e).__name__}", None)
    if not tok:
        return show("키움", "-", False, "키 없음·토큰 실패(Oracle은 공인 IP 등록 필요)", None)
    for tp, label in (("1", "stex_tp=1(KRX)"), ("2", "stex_tp=2(NXT)"), ("3", "stex_tp=3(통합)")):
        body = {"mrkt_tp": "0", "amt_qty_tp": "0", "base_dt": DAY, "stex_tp": tp}
        req = urllib.request.Request(W.BASE + "/api/dostk/sect", json.dumps(body).encode(),
                                     {"Content-Type": "application/json;charset=UTF-8", "authorization": "Bearer " + tok, "api-id": "ka10051"})
        code, j = _http(req)
        rows = _rows(j)
        top = next((r for r in rows if str(r.get("inds_cd", "")).lstrip("0") in ("1", "01")), rows[0] if rows else None)
        msg = f"HTTP {code} " + (f"{j.get('return_code')} {j.get('return_msg', '')}" if isinstance(j, dict) else str(j))
        show("키움", label, isinstance(j, dict) and str(j.get("return_code")) == "0", msg, top)


# ── LS: 투자자별 종합 t1601 — exchgubun(K KRX · N NXT · U 통합) ─────────────
def ls() -> None:
    try:
        import lsapi as L
        tok = L._token()
    except Exception as e:  # noqa: BLE001
        return show("LS", "-", False, f"모듈·토큰 {type(e).__name__}", None)
    if not tok:
        return show("LS", "-", False, "키 없음 또는 토큰 실패", None)
    for ex, label in (("K", "exchgubun=K(KRX)"), ("N", "exchgubun=N(NXT)"), ("U", "exchgubun=U(통합)")):
        inb = {"gubun1": "2", "gubun2": "1", "gubun3": "1", "gubun4": "1", "exchgubun": ex}
        req = urllib.request.Request(L.BASE + "/stock/investor", json.dumps({"t1601InBlock": inb}).encode(), {
            "Content-Type": "application/json; charset=UTF-8", "authorization": f"Bearer {tok}",
            "tr_cd": "t1601", "tr_cont": "N", "tr_cont_key": "", **getattr(L, "UA", {})}, method="POST")
        code, j = _http(req)
        rows = _rows(j)
        msg = f"HTTP {code} " + (f"{j.get('rsp_cd', '')} {j.get('rsp_msg', '')}" if isinstance(j, dict) else str(j))
        show("LS", label, isinstance(j, dict) and bool(rows), msg, rows[0] if rows else None)


def main() -> None:
    print(f"투자자별 순매수 집계 범위 점검 · 기준일 {DAY} · 코스피 · 조회만\n")
    for f in (nh, kis, kiwoom, ls):
        f()
        print()
    print("읽는 법: ✅ = 값이 왔다(외국인·기관 숫자가 KRX 행과 다르면 그 범위가 따로 있다는 뜻)"
          " · ⚠ = 성공 코드인데 빈 값 · ❌ = 거부·미지원·키 없음. 결과를 그대로 Claude에게 붙여 주세요.")


if __name__ == "__main__":
    main()
