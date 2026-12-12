"""Daily Korean credit balances and unpaid-trade liquidations."""

import base64
import json
import re
import subprocess
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from urllib.request import Request, urlopen

from keystore import state_dir, write_private

KST = timezone(timedelta(hours=9))
FREE_SIS = "https://freesis.kofia.or.kr"
VARRO = "https://varro.co.kr/funds/"


def freesis_rows(table, today, columns):
    query = {"dmSearch": {
        "tmpV40": "30", "tmpV41": "1", "tmpV1": "D",
        "tmpV45": (today - timedelta(days=14)).strftime("%Y%m%d"),
        "tmpV46": today.strftime("%Y%m%d"), "OBJ_NM": f"STATSCU01000000{table}BO",
    }}
    request = Request(FREE_SIS + "/meta/getMetaDataList.do", json.dumps(query).encode(), {
        "Content-Type": "application/json", "Referer": FREE_SIS + "/",
    })
    with urlopen(request, timeout=5) as response:
        rows = json.load(response)["ds1"]
    by_date = {}
    for row in rows:
        raw_day = str(row["TMPV1"])
        if not re.fullmatch(r"[0-9]{8}", raw_day):
            continue
        day = datetime.strptime(raw_day, "%Y%m%d").date()
        try:
            values = {key: float(Decimal(str(row[f"TMPV{col}"]).replace(",", "")))
                      for key, col in columns.items()}
        except (ArithmeticError, KeyError):
            continue
        if day <= today and all(0 <= value < 1e10 for value in values.values()):
            by_date[day] = values
    latest, *earlier = sorted(by_date, reverse=True)
    previous = by_date[earlier[0]] if earlier else {}
    return {"date": latest.isoformat(), **by_date[latest],
            "change": {key: value - previous[key] for key, value in by_date[latest].items()
                       if key in previous}}


def varro_snapshot(html, today):
    def card(name):
        section = html.split(f'id="fd-{name}">', 1)[1].split("</details>", 1)[0]
        match = re.search(r'class="ch-u">(\d{1,2})/(\d{1,2}) 기준[^<]*</div>.*?'
                          r'<b class="num">([\d,.]+)</b><small>(조|억) 원</small>', section, re.S)
        month, day, amount, unit = match.groups()
        date = datetime(today.year, int(month), int(day)).date()
        if date > today:
            date = date.replace(year=today.year - 1)
        return date.isoformat(), float(Decimal(amount.replace(",", "")) *
                                       (1_000_000 if unit == "조" else 100)), section

    credit_date, credit, credit_html = card("credit")
    kospi, kosdaq = re.search(r"코스피 ([\d.]+)조 원 · 코스닥 ([\d.]+)조 원", credit_html).groups()
    unpaid_date, unpaid, _ = card("unpaid")
    forced_date, forced, forced_html = card("forced")
    try:
        deposit = dict(zip(("date", "amount"), card("deposit")[:2]))
    except (IndexError, AttributeError, ValueError):
        deposit = {}
    ratio = float(re.search(r"미수금 대비 반대매매 비중 ([\d.]+)%", forced_html)[1])
    return {
        "source": "varro",
        "credit": {"date": credit_date, "total": credit,
                   "kospi": float(Decimal(kospi) * 1_000_000),
                   "kosdaq": float(Decimal(kosdaq) * 1_000_000)},
        "unpaid": {"date": unpaid_date, "amount": unpaid},
        "forced": {"date": forced_date, "amount": forced, "ratio": ratio},
        **({"deposit": deposit} if deposit else {}),
    }


def collect():
    now = datetime.now(KST)
    today = now.date()
    path = state_dir() / "kr_credit.json"
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    snapshot = saved.get("snapshot") or {}
    if 0 <= now.timestamp() - saved.get("checked", 0) < 1800:
        return snapshot
    try:
        credit = freesis_rows("70", today, {"total": 2, "kospi": 3, "kosdaq": 4})
        # 12/12 운영자 "대기 자금 규모도 미수·신용과 같이": 증시자금추이(60) 2열 = 투자자예탁금(백만 원)
        funds = freesis_rows("60", today, {"deposit": 2, "unpaid": 5, "forced": 6, "ratio": 7})
        fresh = {"source": "freesis", "credit": credit,
                 "deposit": {"date": funds["date"], "amount": funds["deposit"],
                             "change": {"amount": funds["change"].get("deposit")}},
                 "unpaid": {"date": funds["date"], "amount": funds["unpaid"],
                            "change": {"amount": funds["change"].get("unpaid")}},
                 "forced": {"date": funds["date"], "amount": funds["forced"], "ratio": funds["ratio"],
                            "change": {"amount": funds["change"].get("forced")}}}
    except (OSError, ValueError, KeyError, TypeError) as err:
        print(f"FreeSIS credit: {err}")
        try:
            html = subprocess.check_output(
                ["curl", "-fsSL", "--max-time", "8", VARRO], timeout=10,
            ).decode("utf-8")
            fresh = varro_snapshot(html, today)
        except (OSError, ValueError, IndexError, AttributeError, TypeError, subprocess.SubprocessError) as err:
            print(f"Varro credit: {err}")
            fresh = {}
    if fresh and all(fresh[key]["date"] >= snapshot.get(key, {}).get("date", "")
                     for key in ("credit", "unpaid", "forced")):
        if fresh["source"] == "freesis" or snapshot.get("source") != "freesis" or any(
            fresh[key]["date"] > snapshot[key]["date"] for key in ("credit", "unpaid", "forced")
        ):
            snapshot = fresh
    write_private(path, json.dumps({"checked": now.timestamp(), "snapshot": snapshot}))
    return snapshot


def publish():
    from nh_quotes import REPO, gh

    snapshot = collect()
    if not snapshot:
        return
    endpoint = f"repos/{REPO}/contents/kr-credit.json"
    try:
        current = gh([endpoint + "?ref=quotes"])
    except RuntimeError:
        current = {}
    if current:
        previous = json.loads(base64.b64decode(current["content"]))
        if previous == snapshot or any(
            previous.get(key, {}).get("date", "") > snapshot[key]["date"]
            for key in ("credit", "unpaid", "forced")
        ):
            return
    payload = {"branch": "quotes", "message": "Update Korean credit and unpaid-trade statistics",
               "content": base64.b64encode(json.dumps(snapshot).encode()).decode()}
    if current:
        payload["sha"] = current["sha"]
    gh(["--method", "PUT", endpoint], payload)
