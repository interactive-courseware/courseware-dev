import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import dev


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.local = Path(directory.name)
        self.enterContext(patch.object(dev, "LOCAL", self.local))
        self.settings = self.local / "settings.json"
        self.settings.write_text(json.dumps({"CW_DATABASE_URL": dev.DEV_DATABASE_URL}))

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
