from copy import deepcopy
import io
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import wave

from fastapi.testclient import TestClient
from apps.api.contract import Episode, JobRequest
from apps.api.main import app
from apps.api.import_scope import ImportScopeError, open_approved_file
from apps.api.store import Problem, Store


BASE = "http://127.0.0.1:18790"
EXAMPLE = {
    "schemaVersion": 1, "title": "Test စကား", "format": "9:16", "fps": 24,
    "cast": [{"id": "a", "name": "Pip", "voiceSlot": 1, "character": "demo-teal"}],
    "environment": "demo-rooftop",
    "shots": [{"id": "s1", "camera": "wide", "action": "idle",
               "lines": [{"id": "l1", "speaker": "a", "text": "You said you needed space."}]}],
}


class ApiTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="studio space မြန်မာ ")
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        env = patch.dict(os.environ, {"STUDIO_DATA_ROOT": str(self.root), "STUDIO_PORT": "18790"})
        env.start()
        self.addCleanup(env.stop)

    def client(self):
        return TestClient(app, base_url=BASE)

    def session(self, client):
        return {"Origin": BASE, "X-Studio-CSRF": client.get("/api/session").json()["csrf"]}

    def test_boundary(self):
        with self.client() as client:
            self.assertEqual(client.get("/health").json()["service"], "agentic-video-editing")
            self.assertEqual(client.get("/health", headers={"Host": "example.test"}).status_code, 403)
            self.assertEqual(client.get("/api/session", headers={"Sec-Fetch-Site": "cross-site"}).status_code, 403)
            self.assertEqual(client.get("/api/projects").status_code, 401)
            self.assertEqual(client.get("/api/examples/space").status_code, 401)
            head = self.session(client)
            self.assertEqual(client.get("/api/examples/space").json()["title"], "A Little Space")
            self.assertEqual(client.get("/api/examples/not-a-template").status_code, 404)
            self.assertEqual(client.post("/api/projects", json=EXAMPLE).status_code, 403)
            self.assertEqual(client.post("/api/projects", json=EXAMPLE, headers={**head, "Origin": "https://evil.test"}).status_code, 403)
            self.assertEqual(client.post("/api/projects", json=EXAMPLE, headers={**head, "Content-Length": str(2 * 1024 * 1024)}).status_code, 413)
            # CLI trust comes from the configured local credential rather than a browser session.
            token = (self.root / "config" / "cli-token").read_text()
            with self.client() as isolated:
                self.assertEqual(isolated.post("/api/projects", json=EXAMPLE, headers={"Authorization": "Bearer no"}).status_code, 401)
                self.assertEqual(isolated.post("/api/projects", json=EXAMPLE, headers={"Authorization": "Bearer " + token}).status_code, 201)

    def test_editor_bookmark_refreshes_local_session_after_restart(self):
        with self.client() as client:
            created = client.post("/api/projects", json=EXAMPLE, headers=self.session(client))
            self.assertEqual(created.status_code, 201)
            url = "/api/projects/" + created.json()["id"]
            previous = client.cookies.get("studio_session")
        with self.client() as reopened:
            reopened.cookies.set("studio_session", previous, domain="127.0.0.1", path="/")
            self.assertEqual(reopened.get(url).status_code, 401)
            self.assertEqual(reopened.get("/api/session", headers={"Origin": "https://foreign.test"}).status_code, 403)
            headers = self.session(reopened)
            self.assertNotEqual(reopened.cookies.get("studio_session"), previous)
            self.assertEqual(reopened.get(url).json()["revision"], 1)
            self.assertEqual(reopened.patch(url, json={"episode": EXAMPLE, "revision": 1}, headers={"Origin": BASE}).status_code, 403)
            self.assertEqual(reopened.patch(url, json={"episode": EXAMPLE, "revision": 1}, headers=headers).status_code, 200)

    def test_project_edit_restore_persists_and_fails_conflicts(self):
        altered = deepcopy(EXAMPLE)
        altered["shots"][0]["lines"][0]["text"] = "New line"
        with self.client() as client:
            auth = self.session(client)
            malformed = deepcopy(EXAMPLE)
            malformed["cast"][0]["voiceSlot"] = 4
            self.assertEqual(client.post("/api/projects", json=malformed, headers=auth).status_code, 422)
            made = client.post("/api/projects", json=EXAMPLE, headers=auth).json()
            url = "/api/projects/" + made["id"]
            dry = client.patch(url, json={"revision": 1, "episode": altered, "dryRun": True}, headers=auth).json()
            self.assertEqual(dry["diff"]["changedLineIds"], ["l1"])
            self.assertEqual(client.get(url).json()["revision"], 1)
            self.assertEqual(client.patch(url, json={"revision": 1, "episode": altered}, headers=auth).json()["revision"], 2)
            stale = client.patch(url, json={"revision": 1, "episode": altered}, headers=auth)
            self.assertEqual(stale.status_code, 409)
            self.assertEqual(stale.json()["currentRevision"], 2)
        with self.client() as client:
            auth = self.session(client)
            self.assertEqual(client.get(url).json()["episode"]["shots"][0]["lines"][0]["text"], "New line")
            restore = client.post(url + "/restore", json={"revision": 2, "sourceRevision": 1}, headers=auth).json()
            self.assertEqual(restore["revision"], 3)
            self.assertEqual(restore["episode"]["shots"][0]["lines"][0]["text"], EXAMPLE["shots"][0]["lines"][0]["text"])
            self.assertEqual(client.post(url + "/archive", json={"revision": 3, "archived": True}, headers=auth).json()["archived"], True)

    def test_manual_caption_revision_bounds_download_and_script_review(self):
        with self.client() as client:
            auth = self.session(client)
            made = client.post("/api/projects", json=EXAMPLE, headers=auth).json()
            url = "/api/projects/" + made["id"]
            endpoint = url + "/captions"
            data = client.get(endpoint).json()
            self.assertEqual(data["generated"][0]["text"], "You said you needed space.")
            first = {**data["generated"][0], "text": "စမ်းသပ်ချက် — Unicode!\nTwo lines.", "startFrame": 0}
            track = {"sourceHash": data["sourceHash"], "cues": [first]}
            for rejected in ([first, {**first, "id": "overlap"}],
                             [{**first, "endFrame": data["durationFrames"] + 1}],
                             [{**first, "text": "one\ntwo\nthree"}],
                             [first, {**first, "startFrame": first["endFrame"], "endFrame": data["durationFrames"]}]):
                attempt = client.patch(endpoint, json={"revision": 1, "track": {**track, "cues": rejected}}, headers=auth)
                self.assertEqual(attempt.status_code, 422, attempt.text)
            saved = client.patch(endpoint, json={"revision": 1, "track": track}, headers=auth)
            self.assertEqual(saved.json()["revision"], 2, saved.text)
            stale = client.patch(endpoint, json={"revision": 1, "track": None}, headers=auth)
            self.assertEqual(stale.status_code, 409)
        with self.client() as reopened:
            auth = self.session(reopened)
            data = reopened.get(endpoint).json()
            self.assertEqual(data["track"], track)
            self.assertFalse(data["needsReview"])
            for fmt in ("srt", "vtt"):
                subtitle = reopened.get(endpoint, params={"format": fmt})
                self.assertIn(first["text"].encode("utf-8"), subtitle.content)
                self.assertEqual(subtitle.content.count(b" --> "), 1)
            episode = reopened.get(url).json()["episode"]
            episode["cast"][0]["name"] = "Pip Robot"
            preserved = reopened.patch(url, json={"revision": 2, "episode": episode}, headers=auth)
            self.assertEqual(preserved.json()["revision"], 3)
            self.assertFalse(reopened.get(endpoint).json()["needsReview"])
            episode["shots"][0]["lines"][0]["text"] = "A shorter line."
            changed = reopened.patch(url, json={"revision": 3, "episode": episode}, headers=auth)
            self.assertEqual(changed.json()["revision"], 4)
            self.assertTrue(reopened.get(endpoint).json()["needsReview"])
            self.assertEqual(reopened.get(endpoint, params={"format": "vtt"}).status_code, 409)
            with patch("apps.api.main.render_ready", return_value=True):
                blocked = reopened.post("/api/jobs", json={
                    "projectId": made["id"], "revision": 4, "idempotencyKey": "caption-review",
                }, headers=auth)
                self.assertEqual(blocked.status_code, 409)
            self.assertEqual(reopened.get(endpoint).json()["track"], track)
            cleared = reopened.patch(endpoint, json={"revision": 4, "track": None}, headers=auth)
            self.assertEqual(cleared.json()["revision"], 5)
            self.assertIn("A shorter line.", reopened.get(endpoint, params={"format": "srt"}).text)

    def test_media_duplicate_unicode_range_and_content_validation(self):
        stream = io.BytesIO()
        with wave.open(stream, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(48000)
            wav.writeframes(bytes(120))
        source = stream.getvalue()
        with self.client() as client:
            auth = self.session(client)
            response = client.post("/api/media", data={"category": "sfx"}, files={"file": ("ခေါင်းလောင်း.wav", source)}, headers=auth)
            self.assertEqual(response.status_code, 201, response.text)
            asset = response.json()
            self.assertEqual(asset["name"], "ခေါင်းလောင်း.wav")
            again = client.post("/api/media", data={"category": "sfx"}, files={"file": ("another.wav", source)}, headers=auth)
            self.assertEqual(again.json()["id"], asset["id"])
            ranged = client.get("/api/media/" + asset["id"] + "/file", headers={"Range": "bytes=0-3"})
            self.assertEqual((ranged.status_code, ranged.content), (206, b"RIFF"))
            self.assertEqual(client.post("/api/media", data={"category": "video"}, files={"file": ("x.mp4", b"<html>bad")}, headers=auth).status_code, 415)

    def test_native_package_revisions(self):
        package_json = json.dumps({"name": "test", "media": []}).encode()
        package = b"OREELPACK01\n" + struct.pack("<I", len(package_json)) + package_json
        with self.client() as client:
            auth = self.session(client)
            made = client.post("/api/projects", json=EXAMPLE, headers=auth).json()
            url = "/api/projects/" + made["id"]
            native = url + "/openreel"
            self.assertEqual(client.get(native).status_code, 404)
            headers = {**auth, "Content-Type": "application/octet-stream", "X-Studio-Revision": "1"}
            self.assertEqual(client.put(native, content=b"not a reel", headers=headers).status_code, 415)
            saved = client.put(native, content=package, headers=headers)
            self.assertEqual(saved.status_code, 200, saved.text)
            self.assertEqual(saved.headers["X-Studio-Revision"], "2")
            self.assertTrue(saved.json()["hasOpenReel"])
            self.assertEqual(client.put(native, content=package, headers=headers).status_code, 409)
        with self.client() as client:
            auth = self.session(client)
            recovered = client.get(native)
            self.assertEqual(recovered.content, package)
            self.assertEqual(recovered.headers["X-Studio-Revision"], "2")
            with patch("apps.api.main.render_ready", return_value=True):
                self.assertEqual(client.post("/api/jobs", json={
                    "projectId": made["id"], "revision": 2, "idempotencyKey": "native-check",
                }, headers=auth).status_code, 409)
            reset = client.post(url + "/restore", json={"revision": 2, "sourceRevision": 1}, headers=auth)
            self.assertEqual(reset.json()["revision"], 3)
            self.assertFalse(reset.json()["hasOpenReel"])

    def test_scoped_cli_import_rejects_out_of_scope_file_and_links(self):
        allowed, other = self.root / "safe files", self.root / "private"
        allowed.mkdir()
        other.mkdir()
        sample, private = allowed / "သံ.wav", other / "account.txt"
        sample.write_bytes(b"sample")
        private.write_bytes(b"must never be read")
        config = self.root / "config"
        config.mkdir()
        with self.assertRaises(ImportScopeError):
            with open_approved_file(str(sample)):
                pass
        (config / "import-roots.json").write_text(json.dumps([str(allowed)]), encoding="utf-8")
        with open_approved_file(str(sample)) as (name, content):
            self.assertEqual((name, content.read()), (sample.name, b"sample"))
        with self.assertRaises(ImportScopeError):
            with open_approved_file(str(private)):
                pass
        link = allowed / "redirect"
        if os.name == "nt":
            result = subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J", str(link), str(other)], capture_output=True)
            if result.returncode != 0:
                self.skipTest("Windows junction creation unavailable")
        else:
            link.symlink_to(other, target_is_directory=True)
        with self.assertRaises(ImportScopeError):
            with open_approved_file(str(link / private.name)):
                pass

    def test_store_recovery_and_dedup(self):
        ws = Store(self.root)
        p = ws.create(Episode.model_validate(EXAMPLE).model_dump())
        req = JobRequest(projectId=p["id"], revision=1, idempotencyKey="same-op")
        a = ws.enqueue(req)
        b = ws.enqueue(req)
        self.assertEqual(a["id"], b["id"])
        with self.assertRaises(Problem) as error:
            ws.enqueue(req.model_copy(update={"quality": "final"}))
        self.assertEqual(error.exception.code, 409)
        ws.claim()
        self.assertEqual(ws.job(a["id"])["state"], "running")
        next_worker = Store(self.root)
        next_worker.recover()
        self.assertEqual(next_worker.job(a["id"])["state"], "interrupted")
        next_worker.update_job(a["id"], "resume")
        next_worker.update_job(a["id"], "cancel")
        self.assertEqual(next_worker.job(a["id"])["state"], "canceled")


if __name__ == "__main__":
    unittest.main()
