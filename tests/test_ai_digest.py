"""12/19 운영자: 분석 채널 요약 — 검사(금지 표현·출처·길이)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import ai_digest as A  # noqa: E402


def test_check_bans_recommendation_target_link():
    ok = {"topics": [{"name": "반도체", "bullets": ["카이에 드 마켓은 수요가 이어진다고 봄"], "srcs": ["카이에 드 마켓"]}]}
    assert A.check(ok, {"카이에 드 마켓"}) == []
    for bad in ("삼성전자 지금 매수하세요", "목표주가 25만원 제시", "자세히는 https://t.me/x"):
        d = {"topics": [{"name": "반도체", "bullets": [bad], "srcs": ["카이에 드 마켓"]}]}
        assert A.check(d), bad
    assert A.check({"topics": [{"name": "x", "bullets": ["a"], "srcs": ["없는 채널"]}]}, {"카이에 드 마켓"})


def test_repo_digest_passes():
    p = Path(__file__).resolve().parents[1] / "data" / "ai_digest.json"
    if p.exists():
        assert A.check(json.loads(p.read_text(encoding="utf-8"))) == []


def test_collect_filters_kinds_and_dupes():
    d = {"updated": 10 * 3600e3, "items": [
        {"ts": 9 * 3600e3, "kind": "시황 분석", "src": "나쁜양파", "text": "A 메모리 가격"},
        {"ts": 9 * 3600e3 + 1, "kind": "시황 분석", "src": "카이에 드 마켓", "text": "A 메모리 가격"},
        {"ts": 9 * 3600e3, "kind": "뉴스", "src": "연합뉴스", "text": "B"},
        {"ts": 9 * 3600e3, "kind": "텔레그램", "src": "여의도스토리", "text": "C", "lv": "하"}]}
    out = A.collect(8, d)
    assert [x["src"] for x in out] == ["나쁜양파"]


def test_views_check():
    base = {"topics": [{"name": "지수", "bullets": ["a"], "srcs": ["나쁜양파"]}]}
    ok = dict(base, views=[{"src": "나쁜양파", "side": "상승", "view": "실적이 받쳐 준다고 봄"}])
    assert A.check(ok, {"나쁜양파"}) == []
    for v in ({"src": "나쁜양파", "side": "롱", "view": "x"}, {"src": "나쁜양파", "side": "상승", "view": "SOXL 지금 매수하세요"},
              {"src": "없는 채널", "side": "하락", "view": "x로 봄"}):
        assert A.check(dict(base, views=[v]), {"나쁜양파"}), v
