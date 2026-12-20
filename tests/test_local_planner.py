import json
import unittest
from pathlib import Path

from integrations.local_llm.planner import AllowedAssets, Planner, PlannerError


class LocalPlannerTests(unittest.TestCase):
    def test_off_by_default_and_rejects_gateway(self):
        with self.assertRaises(PlannerError):
            Planner(transport=lambda *_: self.fail("made a call")).models()
        with self.assertRaises(PlannerError):
            Planner(18789)

    def test_discovery_schema_validation_and_unknown_asset(self):
        episode = json.loads(Path("examples/space.json").read_text(encoding="utf-8"))
        calls = []

        def fake(port, method, path, body, token):
            calls.append((port, method, path, body, token))
            if method == "GET":
                return {"data": [{"id": "local-fixture"}, {"id": None}]}
            return {"choices": [{"message": {"content": json.dumps(episode)}}]}

        assets = AllowedAssets(("demo-teal", "demo-orange"), ("demo-rooftop",),
                               ("wide", "detail"), ("idle", "drop", "grow"), ("demo-star",))
        p = Planner(enabled=True, transport=fake)
        self.assertEqual("A Little Space", p.propose("A rooftop story", "local-fixture", assets).title)
        self.assertEqual("/v1/chat/completions", calls[1][2])
        with self.assertRaises(PlannerError):
            p.propose("A rooftop story", "not-loaded", assets)
        episode["shots"][0]["action"] = "unlisted"
        with self.assertRaises(PlannerError):
            p.propose("A rooftop story", "local-fixture", assets)
        episode["shots"][0]["lines"][0]["speaker"] = "unknown"
        with self.assertRaises(PlannerError):
            p.propose("A rooftop story", "local-fixture", assets)
