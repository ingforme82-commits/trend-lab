"""Offline regression: all auth tests use synthetic tokens and no NH network."""
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import nh_token as T


class TestSingleToken(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        for name, val in {"ROOT": root, "LOG": root, "HOST_PIN": root / "issuer-host"}.items():
            p = patch.object(T, name, val)
            p.start()
            self.addCleanup(p.stop)
        p = patch.object(T, "_identity", return_value=("synthetic", "secret", "https://api.nhplug.com:8443"))
        p.start()
        self.addCleanup(p.stop)
        import socket
        T.HOST_PIN.write_text(socket.gethostname())
        p = patch.object(T, "_issue_http", side_effect=AssertionError("unexpected issue"))
        self.issue = p.start()
        self.addCleanup(p.stop)

    def seed(self, token="synthetic-1", ttl=20000):
        T._write(T.cache_path(), {"token": token, "exp": time.time()+ttl})

    def test_repeat_read_mtime_unchanged(self):
        self.seed()
        p = T.cache_path()
        before = p.stat().st_mtime_ns
        self.assertEqual(T.get_token(), T.get_token())
        self.assertEqual(T.issue(scheduled=True), "valid: skipped")
        self.assertEqual(before, p.stat().st_mtime_ns)
        self.issue.assert_not_called()

    def test_scheduled_and_recover_do_not_preissue(self):
        for ttl in (7199, 30):
            self.seed(ttl=ttl)
            before = T.cache_path().stat().st_mtime_ns
            self.assertEqual(T.issue(scheduled=True), "valid: skipped")
            self.assertEqual(T.issue(), "valid: skipped")
            self.assertEqual(before, T.cache_path().stat().st_mtime_ns)
        self.issue.assert_not_called()

    def test_bind_sdk_root_auth_client_and_raw_paginate(self):
        from types import ModuleType
        self.seed()
        class Error(Exception):
            def __init__(self, msg, **_): super().__init__(msg)
        client, auth, sdk = ModuleType("client"), ModuleType("auth"), ModuleType("nhplug")
        def forbidden(*a, **k):
            self.fail("original SDK auth called")
        client.get_token = auth.get_token = sdk.get_token = forbidden
        client.clear_token = auth.clear_token = sdk.clear_token = forbidden
        exec("def call(path, inp=None):\n"
             "    token = get_token()\n"
             "    if path == 'reject':\n"
             "        clear_token()\n"
             "        get_token(force=True)\n"
             "    return token\n"
             "def paginate(path, inp=None):\n"
             "    yield call(path, inp)\n", client.__dict__)
        sdk.auth, sdk.client, sdk.NhplugError = auth, client, Error
        sdk.call, sdk.paginate = client.call, client.paginate
        preimported_page = sdk.paginate
        before = T.cache_path().stat().st_mtime_ns
        with patch.dict(sys.modules, {"nhplug": sdk}):
            T.bind_sdk()
            T.bind_sdk()
            for getter in (auth.get_token, client.get_token, sdk.get_token):
                self.assertEqual(getter(), "synthetic-1")
                with self.assertRaises(Error):
                    getter(force=True)
            self.assertEqual(list(preimported_page("inquiry")), ["synthetic-1"])
            with self.assertRaises(Error):
                list(sdk.paginate("reject"))
            with self.assertRaises(Error):
                sdk.call("inquiry")
            self.assertEqual(before, T.cache_path().stat().st_mtime_ns)
        self.issue.assert_not_called()

    def test_quote_invalid_http_200_or_400_or_401(self):
        import io
        import urllib.error
        import nh_quotes
        for status in (200, 400, 401):
            self.seed(token=f"synthetic-{status}")
            token = T.get_token()
            body = b'{"rsp_cd":"IGW40043"}'
            before = T.cache_path().stat().st_mtime_ns
            with patch("nh_quotes.urllib.request.urlopen") as urlopen:
                if status == 200:
                    urlopen.return_value.__enter__.return_value = io.BytesIO(body)
                else:
                    urlopen.side_effect = urllib.error.HTTPError("https://example.invalid", status, "", {}, io.BytesIO(body))
                with self.assertRaises(T.TokenError):
                    nh_quotes.current_quote("SOXL", token)
                urlopen.assert_called_once()
            with self.assertRaises(T.TokenError):
                T.get_token()
            self.assertEqual(before, T.cache_path().stat().st_mtime_ns)
        self.issue.assert_not_called()

    def test_extended_next_round_survives_token_error(self):
        import extended
        now = time.time()
        good = {"src": "NH", "live": True, "stale": False, "at": now*1000}
        with patch.object(extended, "nh_gap", return_value=0), \
             patch.object(extended, "_nh_down_until", 0), \
             patch.object(extended, "nh_quote", side_effect=[T.TokenError("unavailable"), good]) as quote, \
             patch.object(extended, "yahoo_quote", return_value=None), \
             patch.object(extended.us_session, "market_session", return_value="POST"):
            self.assertIsNone(extended.quote("SOXL"))
            self.assertEqual(extended.quote("SOXL"), good)
            self.assertEqual(quote.call_count, 2)
        self.issue.assert_not_called()

    def test_chan_current_skips_only_failed_round(self):
        import chan
        from datetime import datetime
        now = datetime(2026, 12, 23, 10, 0, tzinfo=chan.KST)
        response = {"rsp_cd": "00000", "Output_0": {
            "trdprc": 100, "normal_trdprc": 99, "trade_date": "20261223"}}
        quotes = SimpleNamespace(current_quote=lambda *a: response)
        with patch.object(chan, "_nh_jp_client", side_effect=[T.TokenError("unavailable"), (quotes, None, "synthetic")]):
            self.assertIsNone(chan._nh_jp_bar("6981.T", now, []))
            self.assertEqual(chan._nh_jp_bar("6981.T", now, [])[-1], 100)
        self.issue.assert_not_called()

    def test_force_never_issues(self):
        self.seed()
        with self.assertRaises(T.TokenError):
            T.get_token(force=True)
        self.issue.assert_not_called()

    def test_invalid_separate_state_and_cooldown(self):
        self.seed()
        p = T.cache_path()
        before = p.stat().st_mtime_ns
        T._write(T._state_path(), {"last_attempt": time.time()})
        T.reject(T.get_token())
        self.assertEqual(before, p.stat().st_mtime_ns)
        with self.assertRaises(T.TokenError):
            T.get_token()
        self.assertEqual(T.issue(), "cooldown: skipped")
        self.issue.assert_not_called()

    def test_old_rejection_does_not_invalidate_new(self):
        self.seed("new")
        T.reject("old")
        self.assertEqual(T.get_token(), "new")

    def test_failed_issue_also_reserves_cooldown(self):
        self.issue.side_effect = T.TokenError("synthetic failure")
        with self.assertRaises(T.TokenError):
            T.issue()
        self.assertEqual(T.issue(), "cooldown: skipped")
        self.issue.assert_called_once()

    def test_expiration_and_single_rotation(self):
        self.seed(ttl=-1)
        self.issue.side_effect = None
        self.issue.return_value = ("new", time.time()+86400)
        self.assertEqual(T.issue(), "issued")
        self.assertEqual(T.issue(), "valid: skipped")
        self.assertEqual(T.get_token(), "new")
        self.issue.assert_called_once()

    def test_windows_no_read_or_issue(self):
        with patch.object(T.sys, "platform", "win32"):
            with self.assertRaises(T.TokenError):
                T.get_token()
            with self.assertRaises(T.TokenError):
                T.issue()
        self.issue.assert_not_called()

    def test_wrong_host_no_issue(self):
        T.HOST_PIN.write_text("not-this-host")
        with self.assertRaises(T.TokenError):
            T.issue()
        self.issue.assert_not_called()

    def test_migration_checks_cr_candidate(self):
        key, _, url = T._identity()
        old = T.ROOT / f"token-{T._scope(key+chr(13), url)}.json"
        T._write(old, {"token":"legacy", "exp":time.time()+9000})
        with patch.object(T, "_probe", return_value=True):
            self.assertEqual(T.migrate(), "adopted")
        self.assertEqual(T.get_token(), "legacy")
        self.issue.assert_not_called()

    def test_brokers_check_twice_does_not_touch_token_file(self):
        import brokers_check
        import nhfut
        self.seed()
        before = T.cache_path().stat().st_mtime_ns
        auth, client = SimpleNamespace(), SimpleNamespace()
        calls = []
        def call(path, inp, **kw):
            calls.append(client.get_token())
            if path.endswith("dayPeriod"):
                return {"rsp_cd":"00000","Output_0":{"prpr":"100","prdy_vrss":"1"}}
            if path.endswith("night"):
                return {"rsp_cd":"00000","Output_0":{"prpr":"101"}}
            return {"rsp_cd":"00000","Output_0":{"last":"100","rate":"1","diff":"1"}}
        client.call = call
        with patch.dict(sys.modules, {"nhplug":SimpleNamespace(NhplugError=RuntimeError, auth=auth, client=client)}), patch.object(nhfut, "CACHE", T.ROOT / "quotes.json"):
            self.assertTrue(brokers_check.nh_check()[0])
            self.assertTrue(brokers_check.nh_check()[0])
        self.assertGreaterEqual(len(calls), 6)
        self.assertEqual(T.cache_path().stat().st_mtime_ns, before)
        self.issue.assert_not_called()

    def test_legacy_probe_scope_must_match(self):
        self.seed()
        token, _ = T.read_for_credentials("synthetic\r", " secret ", "https://api.nhplug.com:8443")
        self.assertEqual(token, "synthetic-1")
        with self.assertRaises(T.TokenError):
            T.read_for_credentials("other", "secret", "https://api.nhplug.com:8443")
        self.issue.assert_not_called()

    def test_paginate_uses_guard_and_rejects_orders(self):
        self.seed()
        seen = []
        def call(path, inp, **kwargs):
            seen.append(kwargs["cts"])
            return {"Output_0":[]}, SimpleNamespace(has_next=len(seen)==1, cts="next", cts_flag="Y")
        with patch.object(T, "sdk_call", side_effect=call):
            self.assertEqual(len(list(T.sdk_paginate("/krstock/inquiry/v1/dailyOrderExecution", {}))),2)
            with self.assertRaises(T.TokenError):
                list(T.sdk_paginate("/krstock/order/v1/cashSell", {}))
        self.assertEqual(seen,[None,"next"])
        self.issue.assert_not_called()

    def test_sdk_reject_never_replays(self):
        self.seed()
        class Error(Exception):
            def __init__(self, msg, **_):
                super().__init__(msg)
        auth = SimpleNamespace()
        client = SimpleNamespace()
        calls = []
        def call(*args, **kwargs):
            calls.append(client.get_token())
            client.clear_token()
            client.get_token(force=True)  # what official SDK does after 401
            self.fail("no replay allowed")
        client.call = call
        with patch.dict(sys.modules, {"nhplug":SimpleNamespace(NhplugError=Error, auth=auth, client=client)}):
            with self.assertRaises(Error):
                T.sdk_call("/synthetic", {})
        self.assertEqual(len(calls), 1)
        self.issue.assert_not_called()

    def test_sdk_http_200_invalid_marks(self):
        self.seed()
        class Error(Exception):
            def __init__(self, msg, **_): super().__init__(msg)
        auth, client = SimpleNamespace(), SimpleNamespace()
        def call(*a, **k):
            client.get_token()
            return {"rsp_cd":"IGW40043"}
        client.call = call
        with patch.dict(sys.modules, {"nhplug":SimpleNamespace(NhplugError=Error,auth=auth,client=client)}):
            with self.assertRaises(Error):
                T.sdk_call("/synthetic", {})
        with self.assertRaises(T.TokenError): T.get_token()


if __name__ == "__main__":
    unittest.main()
