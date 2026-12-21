import json
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import fresh_price_alert as prices
import run_shadow as runner


class FailureTests(unittest.TestCase):
    @patch.object(prices, "REQUEST_ATTEMPTS", 2)
    @patch.object(prices, "REQUEST_TIMEOUT_SECONDS", 12)
    @patch.object(prices.time, "sleep")
    @patch.object(prices.urllib.request, "build_opener")
    def test_catalog_retry(self, opener, sleep):
        fetch = opener.return_value.open
        response = MagicMock()
        response.__enter__.return_value.read.return_value = b'{"ok":true}'
        fetch.side_effect = [TimeoutError(), response]
        self.assertTrue(prices.request_json(prices.ENDPOINTS["recent"], {})["ok"])
        self.assertEqual([c.kwargs["timeout"] for c in fetch.call_args_list], [12, 24])
        sleep.assert_called_once_with(1)

    @patch.object(prices, "REQUEST_ATTEMPTS", 2)
    @patch.object(prices.time, "sleep")
    @patch.object(prices.urllib.request, "build_opener")
    def test_error_is_sanitized(self, opener, sleep):
        opener.return_value.open.side_effect = TimeoutError("confidential")
        with self.assertRaisesRegex(RuntimeError, "recent.*attempts=2") as err:
            prices.request_json(prices.ENDPOINTS["recent"], {})
        self.assertNotIn("confidential", str(err.exception))

    def test_deadline_and_stale_files(self):
        with tempfile.TemporaryDirectory() as root, patch.object(sys, "argv", [
            "shadow", "--output-root", root, "--data-key-file", "dummy",
            "--garak-password-file", "dummy"]), patch.object(runner.subprocess, "run") as run:
            target = pathlib.Path(root) / runner.dt.datetime.now().astimezone().strftime("%Y-%m-%d")
            target.mkdir()
            (target / "report.json").write_text(json.dumps({"items": []}))
            (target / "snapshot-old.html").write_text("old")
            run.side_effect = subprocess.TimeoutExpired("shadow", 140)
            self.assertEqual(runner.main(), 124)
            run.side_effect = None
            run.return_value.returncode = 0
            self.assertEqual(runner.main(), 1)
            self.assertFalse((target / "shadow-status.json").exists())
