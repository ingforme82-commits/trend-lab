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
    # 종료 시각도 12시간제 — 16:00 은 '~4시'(12/26 운영자: 오후 2시~4시)
    assert s._end("16:00") == "~4시" and s._end("17:30") == "~5시 30분"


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
    # 12/26 운영자: 독서 토론 3회 날짜 확정(12/28 월) · 시작 시각만 미정 → 날짜는 그대로 적고 시각은 time_note 로
    assert "날짜 확정 전" not in txt and "12/28(월)" in txt
    assert "오후" in txt and "오전 10시 · 12/28" not in txt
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


def test_time_note_keeps_date_and_skips_rule_time():
    """날짜는 확정, 시작 시각만 미정 — 시리즈 규칙 시각(오전 10시)을 멋대로 채우지 않는다(12/26 운영자)."""
    site = {"series": {"book": {"short": "독서 토론", "rule": "매월 마지막 주 월요일 오전 10시"}},
            "place": "서울 양재시민의숲역 베델회관 7층", "kakao": "https://invite.kakao.com/tc/p7OX5rMjd0"}
    st = [{"series": "book", "no": 3, "date": "2026-12-28", "time": "",
           "time_note": "오후 (시작 시각 확정 예정)", "book": "『현명한 투자자』 — 벤저민 그레이엄"}]
    txt = _build_with(site, st, "2026-12-26")
    assert "12/28(월) 오후 (시작 시각 확정 예정)" in txt
    assert "오전 10시" not in txt and "날짜 확정 전" not in txt


def _build_with(site, studies, today):
    import json as _j
    from unittest import mock
    def _load(name):
        return site if name == "site.json" else studies
    with mock.patch.object(s, "_load", _load):
        return s.build(today)


def test_today_session_drops_after_end():
    """12/28: 오후 4시에 끝난 독서 토론이 밤까지 남아 있던 문제."""
    b = {"series": "book", "no": 3, "date": "2026-12-28", "time": "14:00", "end": "16:00"}
    assert s.upcoming([b], "2026-12-28", "15:59") == [b]
    assert s.upcoming([b], "2026-12-28", "16:00") == []
    r = {"series": "regular", "no": 9, "date": "2027-01-09", "time": "10:00"}
    assert s.upcoming([r], "2027-01-09", "11:59") == [r] and s.upcoming([r], "2027-01-09", "12:00") == []
    assert s.upcoming([{**b, "time": "", "end": ""}], "2026-12-28", "23:00")     # 시각 미정이면 그날은 남긴다


def test_roll_registers_next_sessions():
    import study_roll as r
    cur = {"parts": [{"items": [{"no": 9, "date": "2027-01-09", "topic": "눌림목 이해"}, {"no": 10, "date": "2027-02-13", "topic": "거래량과 거래대금"}]}]}
    books = {"books": [{"title": "가", "author": "A", "study": "2026-12-28"}, {"title": "나", "author": "B", "study": ""}]}
    st = [{"series": "regular", "date": "2027-01-09", "time": "10:00"}, {"series": "book", "date": "2026-12-28", "time": "14:00", "end": "16:00"}]
    assert r.missing(st, cur, books, "", "2026-12-28", "15:00") == []
    (b,) = r.missing(st, cur, books, "", "2026-12-28", "16:00")
    assert (b["date"], b["no"], b["title"], b["time"]) == ("2027-01-25", 2, "나", "") and "1/25(월) 예정" in b["date_note"]
    g = r.missing(st, cur, books, "", "2027-01-09", "12:00")[0]
    assert (g["date"], g["no"], g["title"]) == ("2027-02-13", 10, "거래량과 거래대금")
    books["books"][1]["study"] = "x"
    assert r.missing(st, cur, books, "", "2026-12-29") == []
