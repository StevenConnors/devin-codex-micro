import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


@unittest.skipUnless(sys.platform == 'darwin', 'requires macOS')
class KeyboardTest(unittest.TestCase):
    def test_check_is_one_shot_without_stdin(self):
        source = Path(__file__).resolve().parents[1] / 'extension' / 'keyboard.m'
        with tempfile.TemporaryDirectory() as tmp:
            helper = Path(tmp) / 'keyboard'
            subprocess.run(['clang', '-fobjc-arc', '-framework', 'Cocoa', '-framework',
                            'ApplicationServices', '-framework', 'CoreGraphics', source, '-o', helper],
                           check=True)
            for stdin in (subprocess.PIPE, subprocess.DEVNULL):
                with subprocess.Popen([helper, '--check'], stdin=stdin, stdout=subprocess.PIPE,
                                      text=True) as check:
                    try:
                        result = check.wait(timeout=3)
                    finally:
                        if check.poll() is None:
                            check.kill()
                    message = check.stdout.read().strip()
                    self.assertIn((result, message), {
                        (0, 'Ready'), (1, 'Devin is not focused'),
                        (1, 'Accessibility permission required'),
                    })
