import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile
import unittest


class SetupTest(unittest.TestCase):
    def test_setup(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / ".config/devin/config.json"
            config.parent.mkdir(parents=True)
            setup = Path(__file__).resolve().parents[1] / "setup_micro.py"

            def run(action, check=True):
                return subprocess.run([sys.executable, str(setup), action], env=dict(os.environ, HOME=tmp),
                                      capture_output=True, check=check)

            original = {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "true"}]}]}, "other": 12}
            config.write_text(json.dumps(original))
            run("enable-hooks")
            run("enable-hooks")
            self.assertEqual(len(json.loads(config.read_text())["hooks"]["Stop"]), 2)
            run("disable-hooks")
            self.assertEqual(json.loads(config.read_text()), original)
            config.write_text("not json")
            self.assertNotEqual(run("enable-hooks", False).returncode, 0)
            self.assertEqual(config.read_text(), "not json")
            agent = plistlib.loads(run("plist").stdout)
            self.assertEqual(agent["ProgramArguments"][-1], "serve")
            self.assertTrue(Path(agent["ProgramArguments"][1]).is_file())
