"""속보 갱신이 멈추지 않게 하는 안전 점검(2026-11-29).

사고: 11/29 02:55 커밋에서 tools/newsgroup.py 의 한글이 '??'로 깨져 저장(PowerShell 인코딩) →
정규식 오류로 live_news 가 시작하자마자 멈춤 → Oracle 속보 갱신이 02:57~17:34 동안 정지.

1) tools/*.py 가 모두 불러와지는지(정규식·문법 오류는 여기서 잡힌다. 서버에 없는 외부 패키지는 건너뜀)
2) 코드 파일에 한글이 깨진 흔적('??|??' 연속, U+FFFD 깨짐 문자)이 없는지
3) newsgroup 이 깨져도 live_news 의 묶기·분류가 대체 동작으로 계속 도는지
"""
import importlib
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
OPTIONAL = {"edge_tts", "requests", "PIL", "telethon", "websocket", "websockets", "cv2", "numpy", "playwright"}


class ToolsImport(unittest.TestCase):
    def test_every_tool_imports(self):
        bad = []
        for f in sorted(TOOLS.glob("*.py")):
            r = subprocess.run([sys.executable, "-c", f"import sys; sys.argv=['x']; import {f.stem}"],
                               cwd=TOOLS, capture_output=True, text=True, timeout=60)
            if r.returncode == 0:
                continue
            last = (r.stderr.strip().splitlines() or [""])[-1]
            m = re.match(r"ModuleNotFoundError: No module named '([^'.]+)", last)
            if m and m.group(1) in OPTIONAL:
                continue                                    # 서버·PC 에만 있는 선택 패키지
            bad.append(f"{f.name}: {last}")
        self.assertEqual(bad, [], "불러오기 실패 — 서버 속보 갱신이 멈출 수 있음:\n" + "\n".join(bad))


class Mojibake(unittest.TestCase):
    PAT = re.compile(r"\?\?\|\?\?|r[\"']\?\?|�")

    def test_no_broken_korean_in_code(self):
        files = subprocess.run(["git", "ls-files", "*.py", "*.js", "*.ps1", "*.sh", "*.html", "*.css"],
                               cwd=ROOT, capture_output=True, text=True).stdout.split()
        bad = []
        for rel in files:
            p = ROOT / rel
            if not p.is_file() or rel.startswith("tests/test_tools_guard.py"):
                continue
            try:
                txt = p.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                bad.append(f"{rel}: UTF-8 아님")
                continue
            for n, line in enumerate(txt.splitlines(), 1):
                if self.PAT.search(line):
                    bad.append(f"{rel}:{n}: {line.strip()[:80]}")
        self.assertEqual(bad, [], "한글이 깨진 흔적(파일을 UTF-8로 다시 저장):\n" + "\n".join(bad[:20]))


class LiveNewsFallback(unittest.TestCase):
    def test_runs_without_newsgroup(self):
        sys.path.insert(0, str(TOOLS))
        try:
            ln = importlib.import_module("live_news")
            saved = sys.modules.get("newsgroup")
            sys.modules["newsgroup"] = None                 # import newsgroup → ImportError(깨진 경우 흉내)
            ln._NG, ln._NG_ERR = None, ""
            ln.log = lambda msg: None
            try:
                items = [{"ts": 1, "text": "a", "src": "x"}, {"ts": 3, "text": "b", "src": "y"}, {"ts": 2, "text": "c", "src": "z"}]
                self.assertEqual([x["ts"] for x in ln.ng_group(items)], [3, 2, 1])
                self.assertIsInstance(ln.tags_of("엔비디아 반도체 실적 발표"), list)
                self.assertTrue(ln._NG_ERR)
            finally:
                if saved is not None:
                    sys.modules["newsgroup"] = saved
                else:
                    sys.modules.pop("newsgroup", None)
                ln._NG, ln._NG_ERR = None, ""
        finally:
            sys.path.remove(str(TOOLS))


if __name__ == "__main__":
    unittest.main()
