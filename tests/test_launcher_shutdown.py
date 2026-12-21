import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import studio_launcher as launcher


class ShutdownTests(unittest.TestCase):
    def test_waits_for_ownership_lock_after_network_and_marker_are_gone(self):
        nonce = "7" * 32
        initial = {"port": 18790, "nonce": nonce}
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with (
                patch.object(launcher, "runtime", return_value=root),
                patch.object(launcher, "health", return_value=True) as health,
                patch.object(launcher, "read_marker", side_effect=[initial, {}, {}]),
                patch.object(launcher, "installation_released", side_effect=[False, True]) as release,
                patch.object(launcher.time, "sleep") as sleep,
            ):
                launcher.stop(18790)
            self.assertTrue((root / ("stop-" + nonce)).is_file())
            self.assertEqual(release.call_count, 2)
            health.assert_called_once()
            sleep.assert_called_once()

    def test_stale_owner_marker_does_not_signal_unrelated_process(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with (
                patch.object(launcher, "runtime", return_value=root),
                patch.object(launcher, "health", return_value=False),
                patch.object(launcher, "installation_released", return_value=True),
            ):
                (root / "owner.json").write_text(json.dumps({"port": 18790, "nonce": "1"*32, "pid": 1}))
                launcher.stop(18790)
            self.assertEqual([p.name for p in root.iterdir()], ["owner.json"])
