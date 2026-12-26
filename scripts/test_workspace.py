import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import dev


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.local = Path(directory.name)
        self.enterContext(patch.object(dev, "LOCAL", self.local))
        self.settings = self.local / "settings.json"
        self.settings.write_text(json.dumps({"CW_DATABASE_URL": dev.DEV_DATABASE_URL, "CW_PUBLIC_ORIGIN": "http://localhost"}))

    @patch("builtins.print")
    @patch.dict(os.environ, CW_DATABASE_URL="external", cw_database_url="external")
    def test_local_database(self, _print):
        with patch.object(dev, "run") as run, patch.object(dev, "database"):
            dev.setup()
            self.assertEqual(run.call_count, 5)
            for call in run.call_args_list[2:]:
                env = call.args[2]
                self.assertEqual(env["CW_DATABASE_URL"], dev.DEV_DATABASE_URL)
                self.assertNotIn("cw_database_url", env)
            with patch("sys.argv", ["dev.py", "test"]):
                dev.main()
            self.assertEqual(run.call_args_list[-2].args[2]["CW_DATABASE_URL"], dev.DEV_DATABASE_URL + "_test")

    def test_invalid_settings_stop_before_setup(self):
        self.settings.write_text('{"CW_DATABASE_URL": "external"}')
        with patch.object(dev, "database") as database, self.assertRaises(SystemExit):
            dev.setup()
        database.assert_not_called()

    def test_start_requires_setup(self):
        self.settings.unlink()
        with patch.object(dev, "database") as database, self.assertRaisesRegex(SystemExit, "setup"):
            dev.start()
        database.assert_not_called()

    @patch("builtins.print")
    @patch.object(dev, "database")
    @patch("os.killpg")
    @patch("subprocess.Popen")
    def test_service_exit(self, popen, killpg, database, _print):
        for code in (7, 0, KeyboardInterrupt):
            with self.subTest(code=code):
                children = [Mock(pid=i, args=["service"]) for i in range(3)]
                popen.side_effect = children
                children[0].poll.return_value = None
                children[1].poll.side_effect = [code]
                if code is KeyboardInterrupt:
                    dev.start()
                else:
                    with self.assertRaises(SystemExit) as error:
                        dev.start()
                    self.assertEqual(error.exception.code, code or 1)
                self.assertEqual(killpg.call_count, 3)
                killpg.reset_mock()
                for child in children:
                    child.wait.assert_called_once()

    def test_rollback_all(self):
        script = Path(__file__).with_name("setup.sh")
        for name in ("uv", "npm"):
            tool = self.local / name
            tool.write_text('#!/bin/sh\necho "$@"\nexit "${' + name + '_status:-0}"\n')
            tool.chmod(0o700)
        env = {"PATH": f"{self.local}:/usr/bin:/bin"}
        command = ["bash", script, "rollback", "all"]
        missing = subprocess.run(command, env=env, capture_output=True)
        self.assertNotEqual(missing.returncode, 0)
        self.assertFalse(missing.stdout)
        command.append("0.1.0")
        result = subprocess.check_output(command, env=env, text=True)
        self.assertIn("courseware-api==0.1.0", result)
        self.assertIn("@farfarfun/courseware-web@0.1.0", result)
        failure = subprocess.run(command, env=env | {"uv_status": "7"}, capture_output=True)
        self.assertEqual(failure.returncode, 7)
        self.assertNotIn(b"courseware-web", failure.stdout)
