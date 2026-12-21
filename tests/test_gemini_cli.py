import io
import json
import os
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import wave

from apps.api.cli import main as studio_main
from integrations.gemini import cli
from test_optional_providers import mock_audio


class VoiceCommands(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "Studio data"
        self.script = Path(tmp.name) / "Voice script.json"
        self.script.write_text(json.dumps({
            "cast": {"1": {"voice": "Kore", "language": "my", "direction": "Secrets stay out of output."},
                     "2": {"voice": "Puck", "language": "en"}},
            "lines": [{"slot": 1, "text": "မင်္ဂလာပါ"}, {"slot": 2, "text": "Fixture transcript"},
                      {"slot": 2, "text": "Fixture transcript"}],
        }, ensure_ascii=False), encoding="utf-8")
        env = patch.dict(os.environ, {
            "STUDIO_DATA_ROOT": str(self.root), "STUDIO_GEMINI_TTS_ENABLED": "1",
            "STUDIO_GEMINI_TTS_DAILY_LIMIT": "3", "GEMINI_API_KEY": "not-a-real-key",
        }, clear=True)
        env.start()
        self.addCleanup(env.stop)
        transport = patch.object(cli.tts, "send_json", return_value=mock_audio())
        self.send = transport.start()
        self.addCleanup(transport.stop)

    def run_voice(self, action, *extra, ok=True):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = studio_main(["voice", action, str(self.script), *extra])
        self.assertEqual(code, 0 if ok else 2, stderr.getvalue())
        return json.loads(stdout.getvalue()) if ok else stderr.getvalue()

    def test_offline_plan_is_read_only_and_reports_dedup(self):
        plan = self.run_voice("plan", "--json")
        self.assertEqual([line["status"] for line in plan["lines"]], ["new", "new", "shared-new"])
        self.assertEqual((plan["new_requests"], plan["remaining_today_utc"]), (2, 3))
        self.assertNotIn("Fixture transcript", str(plan))
        self.assertNotIn("not-a-real-key", str(plan))
        self.assertFalse(self.root.exists())
        self.send.assert_not_called()

    def test_unapproved_runs_never_call_and_batch_budget_does_not_partially_spend(self):
        self.assertIn("--allow-network", self.run_voice("generate", ok=False))
        self.assertIn("run cap", self.run_voice("generate", "--allow-network", "--max-new-requests", "1", ok=False))
        self.assertFalse(self.root.exists())
        self.send.assert_not_called()
        with patch.dict(os.environ, {"STUDIO_GEMINI_TTS_ENABLED": "0"}):
            self.assertIn("Owner enable", self.run_voice("generate", "--allow-network", "--max-new-requests", "2", ok=False))
        with patch.dict(os.environ, {"GEMINI_API_KEY": ""}):
            self.assertIn("GEMINI_API_KEY", self.run_voice("generate", "--allow-network", "--max-new-requests", "2", ok=False))
        self.send.assert_not_called()

    def test_approved_mock_generation_then_cache_only_export(self):
        result = self.run_voice("generate", "--allow-network", "--max-new-requests", "2")
        self.assertEqual(result["new_requests"], 2)
        path = Path(result["manifest"])
        manifest = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual((manifest["state"], manifest["media_role"]), ("complete", "dialogue"))
        self.assertEqual([take["cached"] for take in manifest["takes"]], [False, False, True])
        for take in manifest["takes"]:
            with wave.open(str(path.parent / take["file"]), "rb") as audio:
                self.assertEqual((audio.getframerate(), audio.getnchannels(), audio.getnframes()), (48000, 1, 24000))
        for hidden in ("not-a-real-key", "Fixture transcript", "Secrets stay out of output.", str(self.root)):
            self.assertNotIn(hidden, str(manifest))
        self.assertEqual(self.send.call_count, 2)
        self.assertEqual([c.args[1]["generation_config"]["speech_config"] for c in self.send.call_args_list],
                         [[{"voice": "Kore"}], [{"voice": "Puck"}]])
        with patch.dict(os.environ, {"STUDIO_GEMINI_TTS_ENABLED": "0", "GEMINI_API_KEY": ""}):
            self.assertEqual(self.run_voice("generate")["new_requests"], 0)
            self.assertEqual(self.run_voice("plan")["used_today_utc"], 2)
        self.assertEqual(self.send.call_count, 2)

    def test_ambiguous_provider_outcome_stops_entire_batch(self):
        self.send.side_effect = TimeoutError
        live = ("--allow-network", "--max-new-requests", "2")
        self.assertIn("will not be retried", self.run_voice("generate", *live, ok=False))
        self.assertIn("no retry", self.run_voice("generate", *live, ok=False))
        self.send.assert_called_once()
        self.assertEqual(self.run_voice("plan")["blocked_unique"], 1)

    def test_input_cannot_set_network_credentials_or_choose_a_fourth_voice(self):
        original = json.loads(self.script.read_text(encoding="utf-8"))
        for changed in ({**original, "allow_network": True},
                        {**original, "cast": {**original["cast"], "4": {"voice": "Kore"}}}):
            self.script.write_text(json.dumps(changed), encoding="utf-8")
            self.run_voice("plan", ok=False)
        self.send.assert_not_called()


if __name__ == "__main__":
    unittest.main()
