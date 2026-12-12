"""Run scripts/verify_e2e.py: one real batch through the app window.

The script opens Tk, so like test_startup_smoke.py this runs on the Windows
and macOS CI runners and skips on the headless Linux `test` job. It is run as
a subprocess so its Tk root and app.log never mix with other tests.
"""
import os
import subprocess
import sys
import tkinter as tk
import unittest
from pathlib import Path

SCRIPT = Path(__file__).parent.parent / 'scripts' / 'verify_e2e.py'


class TestVerifyE2E(unittest.TestCase):

    def test_one_batch_fills_every_field_and_keeps_names_out_of_the_log(self):
        try:
            tk.Tk().destroy()
        except tk.TclError as exc:
            self.skipTest(f"no display for Tk: {exc}")
        env = dict(os.environ, PYTHONIOENCODING='utf-8')
        result = subprocess.run([sys.executable, str(SCRIPT)], capture_output=True,
                                text=True, encoding='utf-8', timeout=180, env=env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('verify_e2e: PASSED', result.stdout)


if __name__ == '__main__':
    unittest.main()
