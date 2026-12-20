import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

from integrations.editorial.preflight import EditorialBrief, check

ROOT = Path(__file__).resolve().parents[1]


class EditorialPreflightTest(unittest.TestCase):
    def example(self, name="explainer"):
        return json.loads((ROOT / "examples" / "editorial" / f"{name}.json").read_text(encoding="utf-8"))

    def call(self, filename, text=None):
        env = {**os.environ, "STUDIO_PORT": "18789"}  # Proves that no local API connection is attempted.
        return subprocess.run([sys.executable, "-m", "apps.api.cli", "editorial", "check",
                               "--file", str(filename), "--json"], cwd=ROOT, env=env, text=True,
                              input=text, capture_output=True, timeout=8)

    def test_cli_runs_without_studio_and_does_not_claim_approval(self):
        result = self.call(ROOT / "examples" / "editorial" / "explainer.json")
        self.assertEqual(result.returncode, 0, result.stderr)
        plan = json.loads(result.stdout)
        self.assertEqual(plan["status"], "review_required")
        self.assertEqual(plan["durationSeconds"], 14.0)
        self.assertEqual(plan["suggestedRoute"], "stock_draft_if_recipe_supported")
        self.assertIn("payoffMatchesPromise", plan["manualReviewNeeded"])

    def test_missing_imports_rights_or_claims_block_release(self):
        result = self.call(ROOT / "examples" / "editorial" / "clip.json")
        self.assertEqual(result.returncode, 1)
        plan = json.loads(result.stdout)
        self.assertEqual({i["code"] for i in plan["findings"]}, {"missing_asset", "unresolved_rights"})
        self.assertEqual(plan["suggestedRoute"], "native_editor")
        broken = self.example()
        broken["claims"][0].update(status="unverified", evidence="")
        self.assertEqual(check(EditorialBrief.model_validate(broken))["findings"][0]["code"], "unverified_claim")

    def test_detects_late_hook_conflicts_and_missing_payoff(self):
        sample = self.example()
        sample["hookVariants"][0]["showByFrame"] = 65
        sample["beats"][1]["start"] = 25
        sample["beats"][2]["purpose"] = "loop"
        result = check(EditorialBrief.model_validate(sample))
        self.assertEqual(result["status"], "blocked")
        self.assertTrue({"late_hook","hook_not_in_opening","invalid_timeline","payoff_count"} <=
                        {i["code"] for i in result["findings"]})

    def test_completed_check_still_never_predicts_or_publishes(self):
        sample = self.example()
        sample["review"] = {
            "firstFrameWorksMuted": True, "payoffMatchesPromise": True, "captionsAndSafeAreaReviewed": True,
            "audioAndCutsReviewed": True, "sourceAndRightsReviewed": True,
        }
        result = check(EditorialBrief.model_validate(sample))
        self.assertEqual(result["status"], "checks_passed")
        self.assertTrue(any("publishes" in line for line in result["limits"]))
        bad = copy.deepcopy(sample)
        bad["assets"][0]["attributionRequired"] = True
        self.assertEqual(check(EditorialBrief.model_validate(bad))["status"], "blocked")

    def test_invalid_input_reports_only_field_errors(self):
        sample = self.example()
        sample["secret"] = "NEVER_ECHO_TEXT"
        result = self.call("-", json.dumps(sample))
        self.assertEqual(result.returncode, 2)
        self.assertNotIn("NEVER_ECHO_TEXT", result.stdout)
        self.assertEqual(json.loads(result.stdout)["status"], "invalid_input")
