"""📐 추세 채널 기준점 다시 잡기(12/14 운영자 "섹터별 추세선 다시 잡아보자 · 오늘 미국장 보면서 내일까지 수정 가능하게").

옛 하락 채널 위로 크게 올라섰거나(상단선 +15% 초과) 「채널 재설정 필요」·채널선 교차·고정 기준점이 일봉 범위 밖인 종목만,
최근 15~30봉 안의 스윙 고점·저점(chan.best_anchors, 기존 규칙: 2점·폭 40% 이하·기울기 부호 같음)으로 새 기준점을 고른다.
바꾼 종목은 channels.json 「anchors_trial_20261214」에 이전 값과 함께 남겨, 확인 기간 동안 한 종목씩 되돌리거나 확정할 수 있다.

  python3 tools/reanchor.py list                 # 시험 적용한 종목·이전 기준점
  python3 tools/reanchor.py revert MU SNDK       # 그 종목만 이전 기준점으로(없었으면 공통 기준점으로)
  python3 tools/reanchor.py revert-all           # 전부 되돌리기
  python3 tools/reanchor.py keep                 # 시험 기록만 지우고 새 기준점 확정
  python3 tools/reanchor.py plan news.json       # (적용 없이) 후보 계산 — live 브랜치 news.json 의 chan 일봉으로
  python3 tools/reanchor.py apply news.json      # 후보를 시험 적용

변경 뒤에는 커밋·push(오라클 자동 pull 5분 → 다음 속보 갱신부터 사이트 반영). 판정·시그널 규칙 자체는 바꾸지 않는다.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import chan  # noqa: E402

CONF = Path(__file__).resolve().parent.parent / "data" / "channels.json"
TRIAL = "anchors_trial_20261214"
WINDOWS = (15, 20, 25, 30)
SKIP = {"8046.TW"}                                         # 새 후보도 바로 하단 이탈 — 수평선(전고점·전저점) 판단 유지


def flags(it: dict, out_of_range: set[str]) -> list[str]:
    px, up, lo = it.get("px"), it.get("up_now"), it.get("lo_now")
    f = []
    if it.get("channel_reset"):
        f.append("재설정 필요")
    if it.get("channel_valid") is False:
        f.append("채널선 교차")
    if up and px and up > 0 and (px / up - 1) * 100 > 15:
        f.append("상단선 +15% 초과")
    if lo and px and lo > 0 and px < lo * 0.9:
        f.append("하단선 -10% 미만")
    if it.get("code") in out_of_range:
        f.append("고정 기준점 범위 밖")
    return f


def candidate(rows: list[list], rules: dict) -> tuple[dict, dict] | None:
    px = rows[-1][4]
    for win in WINDOWS:
        a = chan.best_anchors(rows, rules, window=win)
        ch = chan.channel(rows, a, rules) if a else None
        if not ch or ch.get("channel_reset") or not ch["channel_width_valid"] or not ch["lo_now"] > 0:
            continue
        if (ch["up_now"] - ch["lo_now"]) / px > 0.40:
            continue
        return a, ch
    return None


def plan(news: dict, conf: dict) -> list[dict]:
    c = news["chan"]
    out_of_range = {e.split()[0] for e in c.get("errs") or [] if "범위 밖" in e}
    res = []
    for g in c["groups"]:
        for it in g["items"]:
            f = flags(it, out_of_range)
            if not f or not it.get("rows") or it["code"] in SKIP:
                continue
            rows = [list(r) for r in it["rows"]]
            rules = {**conf["contact_rules"], "exclude_days": it.get("odd_days") or []}
            got = candidate(rows, rules)
            entry = {"code": it["code"], "name": it["name"], "cc": g["cc"], "sector": g.get("sector"), "why": f,
                     "old_state": it.get("state")}
            if got:
                a, ch = got
                entry.update(anchors=a, state=chan.state(ch, rows[-1][4], bool(it.get("live"))), up=ch["up_now"], lo=ch["lo_now"],
                             px=rows[-1][4], width_pct=round((ch["up_now"] - ch["lo_now"]) / rows[-1][4] * 100, 1))
            res.append(entry)
    return res


def load() -> dict:
    return json.loads(CONF.read_text(encoding="utf-8"))


def save(conf: dict) -> None:
    CONF.write_text(json.dumps(conf, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def apply(news: dict) -> list[dict]:
    conf = load()
    by = conf.setdefault("anchors_by_code", {})
    trial = conf.setdefault(TRIAL, {"_note": "12/14 운영자 '섹터별 추세선 다시 · 내일까지 수정 가능': 시험 적용. "
                                             "tools/reanchor.py list|revert CODE|revert-all|keep"})
    done = []
    for e in plan(news, conf):
        if not e.get("anchors"):
            continue
        code = e["code"]
        if code not in trial:
            trial[code] = {"prev": by.get(code), "why": e["why"], "old_state": e["old_state"]}
        trial[code].update(new=e["anchors"], new_state=e["state"])
        by[code] = e["anchors"]
        done.append(e)
    save(conf)
    return done


def revert(codes: list[str]) -> list[str]:
    conf = load()
    by = conf.setdefault("anchors_by_code", {})
    trial = conf.get(TRIAL) or {}
    done = []
    for code in [k for k in trial if k != "_note"] if codes == ["*"] else codes:
        t = trial.pop(code, None)
        if t is None:
            continue
        if t.get("prev"):
            by[code] = t["prev"]
        else:
            by.pop(code, None)
        done.append(code)
    if len(trial) <= 1:
        conf.pop(TRIAL, None)
    save(conf)
    return done


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    cmd = argv[0] if argv else "list"
    if cmd in ("plan", "apply"):
        news = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
        rows = plan(news, load()) if cmd == "plan" else apply(news)
        for e in rows:
            new = f"{e['state']} · 상단 {e['up']:.6g} · 하단 {e['lo']:.6g} · 폭 {e['width_pct']}%" if e.get("anchors") else "후보 없음(그대로)"
            print(f"{e['code']:10} {e['name'][:14]:14} {','.join(e['why'])} | {e['old_state']} → {new}")
        return 0
    if cmd == "list":
        trial = load().get(TRIAL) or {}
        for code, t in trial.items():
            if code != "_note":
                print(f"{code:10} {t.get('old_state')} → {t.get('new_state')} · 이전 {t.get('prev') or '공통 기준점'}")
        return 0
    if cmd == "revert":
        print("되돌림:", " ".join(revert(argv[1:])) or "없음")
        return 0
    if cmd == "revert-all":
        print("되돌림:", " ".join(revert(["*"])) or "없음")
        return 0
    if cmd == "keep":
        conf = load()
        n = len([k for k in conf.pop(TRIAL, {}) if k != "_note"])
        save(conf)
        print(f"확정: {n}종목")
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
