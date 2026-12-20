"""No paid calls and no real model dependency in Studio API tests."""
import json
import os
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from apps.api.main import app
from apps.api.local_planner import known_assets
from integrations.local_llm.planner import Planner

ADDRESS = "http://127.0.0.1:18790"
IDEA = {"idea": "Two robots encounter a star.", "model": "fixture-model"}


class PlannerApiTest(unittest.TestCase):
    def test_disabled_by_default_and_requires_browser_auth_and_csrf(self):
        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ, {
            "STUDIO_DATA_ROOT": root, "STUDIO_PORT": "18790", "STUDIO_LOCAL_LLM_ENABLED": "0",
        }), patch("apps.api.local_planner.planner_for_owner") as factory, TestClient(app, base_url=ADDRESS) as client:
            self.assertEqual(client.get("/api/local-models").status_code, 401)
            csrf = client.get("/api/session").json()["csrf"]
            self.assertEqual(client.get("/api/local-models").json()["status"], "disabled")
            self.assertEqual(client.post("/api/proposals", json=IDEA).status_code, 403)
            self.assertEqual(client.post("/api/proposals", json=IDEA,
                                         headers={"Origin": ADDRESS, "X-Studio-CSRF": csrf}).status_code, 503)
            factory.assert_not_called()

    def test_discovered_model_returns_unsaved_proposal_and_rejects_unknown_assets(self):
        from apps.api.settings import REPO
        draft = json.loads((REPO / "examples" / "space.json").read_text(encoding="utf-8"))
        seen = []

        def transport(port, method, path, body, token):
            seen.append((method, path))
            if path == "/v1/models":
                return {"data": [{"id": "fixture-model"}]}
            self.assertIn("supported", body["messages"][1]["content"])
            return {"choices": [{"message": {"content": json.dumps(draft)}}]}

        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ, {
            "STUDIO_DATA_ROOT": root, "STUDIO_PORT": "18790", "STUDIO_LOCAL_LLM_ENABLED": "1",
        }), patch("apps.api.local_planner.planner_for_owner",
                  return_value=Planner(enabled=True, transport=transport)), TestClient(app, base_url=ADDRESS) as client:
            self.assertIn("demo-star", known_assets().props)
            csrf = client.get("/api/session").json()["csrf"]
            auth = {"Origin": ADDRESS, "X-Studio-CSRF": csrf}
            self.assertEqual(client.get("/api/local-models").json()["models"], ["fixture-model"])
            result = client.post("/api/proposals", json=IDEA, headers=auth)
            self.assertEqual(result.status_code, 200, result.text)
            self.assertEqual(result.json()["episode"]["title"], draft["title"])
            self.assertEqual(client.get("/api/projects").json()["projects"], [])
            self.assertEqual(client.post("/api/proposals", json={**IDEA, "model": "bad"}, headers=auth).status_code, 422)
            draft["shots"][0]["prop"] = "unregistered"
            self.assertEqual(client.post("/api/proposals", json=IDEA, headers=auth).status_code, 422)
            self.assertIn(("POST", "/v1/chat/completions"), seen)


if __name__ == "__main__":
    unittest.main()
