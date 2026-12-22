"""Offline cron installation test using a temporary fake crontab command."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class CronTest(unittest.TestCase):
    def test_install_idempotent_and_dry_run(self):
        script = Path(__file__).resolve().parents[1] / "scripts" / "oracle_nh_token_install.sh"
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            bin_ = home / "bin"
            bin_.mkdir()
            (home / ".nhplug").mkdir()
            (home / ".nhplug" / "issuer-host").write_text("fake-oracle\n")
            tab = home / "tab"
            orig = ("0 4 * * * /bin/true\n"
                    "# trl-nh-token migration note\n"
                    "25 6 * * * /home/ubuntu/trendlab/nh_token_issue.py\n"
                    "25 6 * * * /bin/legacy-issuer # trl-nh-token\n")
            tab.write_text(orig)
            for name, body in {
                "hostname": "echo fake-oracle",
                "date": "echo +0900",
                "crontab": 'if [ "$1" = -l ]; then cat "$HOME/tab"; else cp "$1" "$HOME/tab"; fi',
            }.items():
                p = bin_ / name
                p.write_text("#!/bin/sh\n" + body + "\n")
                p.chmod(0o700)
            env = dict(os.environ, HOME=str(home), PATH=f"{bin_}:{os.environ['PATH']}", TRL_PYTHON=sys.executable)
            def run(mode):
                return subprocess.run(["bash", str(script), mode], env=env, check=True, capture_output=True, text=True)
            run("--dry-run")
            self.assertEqual(tab.read_text(), orig)
            run("--apply")
            first = tab.read_text()
            self.assertNotIn("nh_token_issue.py", first)
            self.assertNotIn("/bin/legacy-issuer", first)
            self.assertIn("# trl-nh-token migration note", first)
            self.assertEqual(first.count(" scheduled "), 1)
            self.assertEqual(first.count(" recover "), 1)
            self.assertIn("0 4 * * * /bin/true", first)
            run("--apply")
            self.assertEqual(tab.read_text(), first)

            # A similarly named but untagged job must stop, not be deleted.
            unknown = first + "0 3 * * * /bin/trl-nh-token-other\n"
            tab.write_text(unknown)
            blocked = subprocess.run(["bash", str(script), "--apply"], env=env, capture_output=True, text=True)
            self.assertNotEqual(blocked.returncode, 0)
            self.assertEqual(tab.read_text(), unknown)
