"""12/20 운영자: 매일 방문 통계 슬랙 — 조회 실패는 0이 아니라 '확인 불가'."""
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import slack_visits as S  # noqa: E402

KST = timezone(timedelta(hours=9))


def test_report_none_is_unknown_and_sources():
    now = datetime(2026, 12, 20, 8, 13, tzinfo=KST)
    days = [{"day": f"2026-12-{d:02d}", "v": 10 + d, "pv": 30, "kakao": 1} for d in range(12, 20)] + [{"day": "2026-12-20", "v": None, "pv": 3, "kakao": 0}]
    d = {"counter": {"days": days, "total": {"v": 900, "u": 400, "kakao": 50}},
         "channels": {"days": [{"day": "2026-12-19", "human_windows": 40, "new": 12, "returning": 9, "sources": {"naver": 7, "direct": 20, "kakao": 3}}],
                      "return_rate_30d": {"new_browsers": 100, "came_back": 25}}, "oracle": {"online": 2}}
    t = S.report(d, now)
    assert "어제(12-19) 방문 29" in t and "오늘(12-20) 지금까지 방문 확인 불가" in t
    assert "직접 20 · 네이버 7 · 카카오 3" in t and "30일 재방문율 25%" in t
    assert "최근 7일 방문 182" in t
