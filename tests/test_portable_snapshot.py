import io
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import wave
from zipfile import ZipFile

from fastapi.testclient import TestClient

from apps.api.main import app


BASE = "http://127.0.0.1:18790"
EPISODE = json.loads((Path(__file__).resolve().parents[1] / "examples" / "space.json").read_text(encoding="utf-8"))


def wav_fixture():
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(48000)
        file.writeframes(bytes(1024))
    return buffer.getvalue()


def session(client):
    return {"Origin": BASE, "X-Studio-CSRF": client.get("/api/session").json()["csrf"]}


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        fixture = tempfile.TemporaryDirectory(prefix="Studio portability မြန်မာ ")
        self.addCleanup(fixture.cleanup)
        self.folder = Path(fixture.name)
        self.wav = wav_fixture()
        self.native = b"OREELPACK01\n" + struct.pack("<I", 2) + b"{}"

    def install(self, name):
        return patch.dict(os.environ, {"STUDIO_DATA_ROOT": str(self.folder / name), "STUDIO_PORT": "18790"})

    def project_snapshot(self):
        with self.install("before"), TestClient(app, base_url=BASE) as client:
            headers = session(client)
            made = client.post("/api/projects", json=EPISODE, headers=headers).json()
            path = "/api/projects/" + made["id"]
            saved = client.put(path + "/openreel", content=self.native, headers={
                **headers, "X-Studio-Revision": "1", "Content-Type": "application/octet-stream",
            })
            self.assertEqual(saved.status_code, 200, saved.text)
            asset = client.post("/api/media", data={"category": "sfx"},
                                files={"file": ("မြန်မာ.wav", self.wav)}, headers=headers).json()
            client.post("/api/media", data={"category": "dialogue"},
                        files={"file": ("Not Selected.wav", self.wav)}, headers=headers)
            self.assertEqual(client.get(path + "/snapshot?revision=99").status_code, 404)
            original = client.get(path + "/snapshot?revision=1")
            with ZipFile(io.BytesIO(original.content)) as archive:
                self.assertEqual(archive.namelist(), ["manifest.json"])
            response = client.get(path + "/snapshot", params={"revision": 2, "assets": asset["id"]})
            self.assertEqual(response.status_code, 200, response.text if response.status_code != 200 else None)
            return made, asset, response.content

    def test_move_and_reopen_exact_snapshot_in_another_install(self):
        previous, asset, snapshot = self.project_snapshot()
        with self.install("destination"), TestClient(app, base_url=BASE) as client:
            head = {"Content-Type": "application/zip"}
            self.assertEqual(client.post("/api/projects/import", content=snapshot, headers=head).status_code, 401)
            headers = {**head, **session(client)}
            result = client.post("/api/projects/import", content=snapshot, headers=headers)
            self.assertEqual(result.status_code, 201, result.text)
            data = result.json()
            new = data["project"]
            ident = data["assetMap"][asset["id"]]
            self.assertNotEqual(previous["id"], new["id"])
            self.assertEqual(new["episode"], previous["episode"])
            self.assertEqual(new["revision"], 1)
            self.assertEqual(data["sourceRevision"], 2)
            self.assertTrue(new["hasOpenReel"])
            self.assertEqual(client.post("/api/projects/import", content=snapshot,
                                         headers=headers).json()["assetMap"][asset["id"]], ident)
            self.assertEqual(len(client.get("/api/media").json()["media"]), 1)
        with self.install("destination"), TestClient(app, base_url=BASE) as client:
            session(client)
            self.assertEqual(client.get("/api/projects/" + new["id"] + "/openreel").content, self.native)
            self.assertEqual(client.get("/api/media/" + ident + "/file").content, self.wav)

    def test_incomplete_snapshot_does_not_add_rows(self):
        _, _, snapshot = self.project_snapshot()
        buffer = io.BytesIO()
        with ZipFile(io.BytesIO(snapshot)) as original, ZipFile(buffer, "w") as rebuilt:
            for name in original.namelist():
                content = original.read(name)
                if name == "media/0":
                    content = content[:-1] + b"X"
                rebuilt.writestr(name, content)
        with self.install("invalid"), TestClient(app, base_url=BASE) as client:
            headers = {**session(client), "Content-Type": "application/zip"}
            result = client.post("/api/projects/import", content=buffer.getvalue(), headers=headers)
            self.assertEqual(result.status_code, 422, result.text)
            self.assertEqual(client.get("/api/projects").json()["projects"], [])
            self.assertEqual(client.get("/api/media").json()["media"], [])
