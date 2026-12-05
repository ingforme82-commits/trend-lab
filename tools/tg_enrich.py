"""텔레그램 글 보강 — 링크 제목 · 사진 글자(OCR) · PDF 글자(12/6 운영자 "사진·PDF·링크도 분석, 텔레그램 내용 매우 중요").

Oracle 사이트 만들기 단계는 보안상 인터넷·외부 프로그램 실행이 막혀 있어서(oracle_site_runtime build_guard),
그 바로 앞에서 이 파일이 따로 돌아 결과를 고정 폴더(TRL_CACHE_DIR)에 저장한다. 사이트 만들기는 저장된 결과만 읽는다(TRL_NET_OFF).
- 링크: 링크만 올린 글·'속보 + 링크' 글 → 기사 제목·언론사(linktitle, 링크 자체는 사이트에 싣지 않음).
- 사진: Tesseract(kor+eng). PDF: pypdf 앞 2쪽. 결과는 앞 600자만 캐시, 사이트에는 제목 + 한 줄만(live_news).
- 한 회차 시간 예산 안에서만(기본 30초). 실패해도 사이트 게시는 계속된다.

  python3 tools/tg_enrich.py            # 한 회차
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import time
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
BUDGET_S = float(os.environ.get("TRL_ENRICH_BUDGET", "30"))
LINKS_PER_RUN = 25


def _stub(name: str, attr: str) -> None:
    if name not in sys.modules:
        m = types.ModuleType(name)
        setattr(m, attr, lambda *a, **k: False)
        sys.modules[name] = m


def run(db: Path, now: float | None = None) -> dict:
    t0 = time.monotonic()
    _stub("tg_alert", "alert")
    _stub("kakao_notify", "notify")
    import linktitle
    import live_news as ln
    import media_text
    out: dict = {"links_ok": 0, "links_tried": 0}
    if not db.is_file():
        return {"error": "DB 없음"}
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=5)
    try:
        since = datetime.fromtimestamp(now or time.time(), timezone.utc) - timedelta(hours=ln.KEEP_H_TG)
        rows = ln._tg_rows(con, since.isoformat())
    finally:
        con.close()
    # 1) 링크 제목
    linktitle._state["left"] = LINKS_PER_RUN
    for ch, _, text, _, _, _ in rows:
        if time.monotonic() - t0 > BUDGET_S / 2 or linktitle._state["left"] <= 0:
            break
        text = text or ""
        m = ln.URL_ONLY.match(text)
        url = m.group(1) if m else None
        if not url:
            u = ln.URL_ANY.search(text)
            h = ln.clean_line(text)[0] if u else ""
            if u and (len(h) < 12 or ln.DOMAIN_ONLY.fullmatch(h.strip())):
                url = u.group(0)
        if url:
            before = linktitle._state["left"]
            got = linktitle.title_for(url)
            out["links_tried"] += before - linktitle._state["left"]
            out["links_ok"] += bool(got) and before != linktitle._state["left"]
    # 2) 사진·PDF 글자
    cands = []
    for ch, _, text, _, mtype, path in rows:
        k = ln.media_kind(ch, mtype) if path else None
        if k and ln._thin(text or ""):
            cands.append((k, path))
    left = BUDGET_S - (time.monotonic() - t0)
    media_text.MAX_OCR_PER_RUN, media_text.MAX_PDF_PER_RUN, media_text.BUDGET_S = 3, 4, max(left, 0)
    media_text.OCR_TIMEOUT_S, media_text.MAX_TRY = 25, 4     # 12/6 Oracle: kor+eng 한 장이 8초를 넘겨 전부 실패하던 것
    out["media"] = media_text.process(cands, left) if cands and left > 2 else {"cands": len(cands)}
    out["media_cands"] = len(cands)
    out["took_s"] = round(time.monotonic() - t0, 1)
    return out


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    db = Path(os.environ.get("TRL_TG_DB") or Path.home() / ".local/share/trl/telegram/tgr.sqlite3")
    res = run(db)
    cache = os.environ.get("TRL_CACHE_DIR")
    if cache:
        Path(cache).mkdir(parents=True, exist_ok=True)
        (Path(cache) / "enrich-report.json").write_text(json.dumps({"at": time.time(), **res}, ensure_ascii=False, default=str), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
