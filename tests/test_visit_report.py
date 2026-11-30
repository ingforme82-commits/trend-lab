import contextlib
import importlib.util
import io
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("visit_report", Path(__file__).resolve().parents[1] / "tools" / "visit_report.py")
report = importlib.util.module_from_spec(spec)
spec.loader.exec_module(report)


class VisitReportTest(unittest.TestCase):
    def test_default_only_saves_site_brief_without_notification_import(self):
        real_import = __import__
        def guarded_import(name, *args, **kwargs):
            if "kakao" in name:
                self.fail("Kakao module must never load")
            return real_import(name, *args, **kwargs)
        with patch.object(report.sys, "argv", ["visit_report.py"]), patch.object(report, "save_brief") as save, patch.object(report, "get", side_effect=AssertionError("No report collection needed")), patch("builtins.__import__", side_effect=guarded_import), contextlib.redirect_stdout(io.StringIO()):
            report.main()
        save.assert_called_once_with()


class VisitGetTest(unittest.TestCase):
    """11/30 운영자: abacus 조회 실패를 0으로 표시하지 않는다(404만 0), 실패는 1회 재시도."""

    def _err(self, code):
        import urllib.error
        import email.message
        h = email.message.Message()
        if code == 429:
            h["ratelimit-reset"] = "3"
        return urllib.error.HTTPError("u", code, "x", h, None)

    def test_404_is_zero_429_is_failure_after_retry(self):
        with patch("time.sleep"), patch.object(report.urllib.request, "urlopen", side_effect=self._err(404)) as u:
            self.assertEqual(report.get("v-1"), 0)
            self.assertEqual(u.call_count, 1)
        with patch("time.sleep") as sl, patch.object(report.urllib.request, "urlopen", side_effect=self._err(429)) as u:
            self.assertIsNone(report.get("v-1"))
            self.assertEqual(u.call_count, 2)
            self.assertEqual(sl.call_args_list[1][0][0], 3.5)                   # ratelimit-reset 3초 + 0.5 기다린 뒤 재시도
        self.assertEqual(report.n(None), "조회 실패")
        self.assertEqual(report.n(0), "0")

    def test_retry_success(self):
        class R:
            def __enter__(self): return io.BytesIO(b'{"value":24}')
            def __exit__(self, *a): return False
        with patch("time.sleep"), patch.object(report.urllib.request, "urlopen", side_effect=[TimeoutError(), R()]):
            self.assertEqual(report.get("v-20261130"), 24)
