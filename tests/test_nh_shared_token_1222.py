"""12/22: 시세 수집은 NH 토큰을 발급하지 않고 모의 자동매매와 같은 공유 파일만 쓴다."""
import json
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import nh_quotes as N


class Auth:
    def __init__(self, d, token=None):
        self.f = d / "token-x.json"
        if token:
            self._write_file_cache(token, time.time() + 9999)

    def cache_path(self):
        return self.f

    def _read_file_cache(self):
        try:
            j = json.loads(self.f.read_text())
            return j["token"], j["exp"]
        except OSError:
            return None

    def _write_file_cache(self, t, e):
        self.f.write_text(json.dumps({"token": t, "exp": e}))


@pytest.fixture
def env(tmp_path, monkeypatch):
    def make(shared=None, own=None, live=(), net=True, ttl=9999):
        a = Auth(tmp_path, shared)
        monkeypatch.setattr(N, "OWN_TOKEN", tmp_path / "own.json")
        monkeypatch.setattr(N, "_served", {"token": None, "until": 0.0})
        monkeypatch.setattr(N, "_nh_auth", lambda p: a)
        if own:
            N.OWN_TOKEN.write_text(json.dumps({"token": own, "expires": time.time() + ttl}))
        a.calls = []

        def req(path, payload, token=None):
            assert "oauth2" not in path, "발급하면 안 됨"
            a.calls.append(token)
            if not net:
                raise OSError("net")
            return {"rsp_cd": "00000" if token in live else "IGW40043"}
        monkeypatch.setattr(N, "request", req)
        return a
    return make


def own():
    return json.loads(N.OWN_TOKEN.read_text())["token"]


def test_reads_shared_without_probe(env):
    a = env(shared="S")
    assert N.access_token(None) == "S" and a.calls == []


def test_live_own_moves_to_dead_shared(env):
    a = env(shared="DEAD", own="LIVE", live=("LIVE",))
    assert N.access_token(None) == "LIVE" and N.access_token(None) == "LIVE"
    assert a._read_file_cache()[0] == "LIVE" and own() == "LIVE" and a.calls == ["DEAD", "LIVE"]


def test_live_shared_wins_and_own_mirrors(env):
    a = env(shared="S", own="OLD", live=("S", "OLD"))
    assert N.access_token(None) == "S" and own() == "S" and a._read_file_cache()[0] == "S"


def test_expired_own_mirrors_shared(env):
    a = env(shared="S", own="OLD", ttl=1)
    assert N.access_token(None) == "S" and own() == "S" and a.calls == []


def test_missing_shared_uses_live_own(env):
    a = env(own="LIVE", live=("LIVE",))
    assert N.access_token(None) == "LIVE" and a._read_file_cache()[0] == "LIVE"


def test_network_error_changes_nothing(env):
    a = env(shared="S", own="OWN", net=False)
    assert N.access_token(None) == "S" and a._read_file_cache()[0] == "S" and own() == "OWN"


def test_rejected_never_issues(env):
    a = env(shared="S")
    N.access_token(None)
    with pytest.raises(RuntimeError):
        N.access_token(None, force=True)
    a._write_file_cache("NEW", time.time() + 9999)
    assert N.access_token(None, force=True) == "NEW"


def test_missing_never_issues(env):
    env()
    with pytest.raises(RuntimeError):
        N.access_token(None)
