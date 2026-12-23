import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import study_cta as s  # noqa: E402


def test_past_sessions_dropped():
    st = [{"series": "regular", "no": 8, "date": "2026-12-12", "time": "10:00", "title": "캔들"},
          {"series": "regular", "no": 9, "date": "2027-01-09", "time": "10:00", "title": "눌림목 이해"},
          {"series": "book", "no": 3, "date": "2026-12-28", "time": "", "book": "『현명한 투자자』"}]
    ups = s.upcoming(st, "2026-12-20")
    assert [x["no"] for x in ups] == [3, 9]
    assert [x["no"] for x in s.upcoming(st, "2026-12-29")] == [9]


def test_build_has_no_past_dates():
    txt = s.build("2026-12-20")
    assert "12/12(토)" not in txt and "1/9(토)" in txt
    assert s.stale_dates(txt, "2026-12-20") == []


def test_stale_dates():
    assert s.stale_dates("8회 · 12/12(토) · 2027. 1. 9(토)", "2026-12-20") == ["12/12(토)"]
    assert s.stale_dates("<h3>2026년 12월 28일(월)</h3>", "2026-12-29") == ["2026년 12월 28"]


def test_hour():
    assert s._hour("10:00") == "오전 10시" and s._hour("13:30") == "오후 1시 30분" and s._end("12:00") == "~12시"


def test_curriculum_line():
    cur = {"parts": [{"name": "PART 2. 자리와 수급을 읽는다", "items": [
        {"no": 9, "date": "2027-01-09", "topic": "눌림목 이해"}, {"no": 10, "date": "2027-02-13", "topic": "거래량과 거래대금"}]}]}
    line = s.curriculum_line({"series": "regular", "no": 9, "date": "2027-01-09"}, cur)
    assert line == "📚 커리큘럼 PART 2. 자리와 수급을 읽는다 — 눌림목 이해 → 거래량과 거래대금"
    assert "2/13" not in line   # 확정 전 뒤 회차 날짜는 넣지 않는다
    assert s.curriculum_line({"series": "book", "no": 3}, cur) == ""
    assert s.curriculum_line({"series": "regular", "no": 99, "date": "2030-01-01"}, cur) == ""


def test_cmo_html_uses_current_schedule(monkeypatch):
    import cmo_post
    monkeypatch.setattr(cmo_post, "gh", lambda *args: (_ for _ in ()).throw(AssertionError("legacy CTA")))
    txt = cmo_post.cta("2026-12-23")
    assert "12/12(토)" not in txt
    assert "1/9(토)" in txt and "눌림목 이해" in txt
    assert "날짜 확정 전" in txt and "12/29(화)" in txt
    assert "최초 30분 무료" in txt
    assert "거래량과 거래대금" in txt
    assert txt.count('href="https://invite.kakao.com/tc/p7OX5rMjd0"') == 1
    assert "특정 종목을 추천하지 않고 수익을 보장하지 않습니다" in txt
    assert "1/9(토)" not in cmo_post.cta("2027-01-10")


def test_cmo_html_missing_data_never_uses_old_cta(monkeypatch):
    import cmo_post
    def unavailable(*args, **kwargs):
        raise OSError("missing")
    monkeypatch.setattr(s, "build", unavailable)
    monkeypatch.setattr(cmo_post, "gh", lambda *args: "12/12(토)")
    txt = cmo_post.cta("2026-12-23")
    assert "12/12" not in txt and "다음 일정은 TRL 사이트" in txt
