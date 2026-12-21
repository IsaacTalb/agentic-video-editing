"""Offline launcher/CLI boundary. Run with Python from a path with spaces."""
from __future__ import annotations

import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from unittest import TestCase, main

python = sys.executable
ROOT = Path(__file__).resolve().parents[1]
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def vacant_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class LauncherSmoke(TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="Studio QA 演示 ")
        self.addCleanup(self.temp.cleanup)
        self.port = vacant_port()
        self.env = os.environ.copy()
        self.env.update(STUDIO_PORT=str(self.port), STUDIO_DATA_ROOT=self.temp.name, PYTHONUTF8="1")
        self.env.pop("GEMINI_API_KEY", None)
        self.addCleanup(self.launch, "stop", check=False)

    def invoke(self, module, *args, check=True):
        p = subprocess.run([python, "-m", module, *args], cwd=ROOT, env=self.env,
                           capture_output=True, text=True, encoding="utf-8", timeout=85)
        if check:
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        return p

    def launch(self, *args, check=True):
        return self.invoke("scripts.studio_launcher", *args, check=check)

    def cli(self, *args):
        return json.loads(self.invoke("apps.api.cli", *args, "--json").stdout)

    def test_occupied_port_and_stale_marker(self):
        stale = Path(self.temp.name) / "runtime" / str(self.port) / "owner.json"
        stale.parent.mkdir(parents=True)
        stale.write_text(json.dumps({"port": self.port, "pid": os.getpid(), "nonce": "1" * 32}), encoding="ascii")
        self.assertIn("No running studio", self.launch("stop").stdout)
        with socket.socket() as other:
            other.bind(("127.0.0.1", self.port))
            other.listen()
            result = self.launch("start", "--no-browser", check=False)
            self.assertEqual(result.returncode, 1)
            self.assertIn("is busy", result.stderr)
        report = json.loads(self.launch("doctor", "--json").stdout)
        self.assertEqual(report["availability"], "free")
        self.assertIn("blender", report["versions"])

    def test_offline_job_and_owned_restart(self):
        start = self.launch("start", "--no-browser").stdout
        self.assertIn(f":{self.port}", start)
        marker = Path(self.temp.name) / "runtime" / str(self.port) / "owner.json"
        owner = json.loads(marker.read_text(encoding="utf-8"))
        self.launch("start", "--no-browser")
        self.assertEqual(owner, json.loads(marker.read_text(encoding="utf-8")))
        with opener.open(f"http://127.0.0.1:{self.port}/", timeout=5) as response:
            self.assertRegex(response.read(2048).decode(), r"(?i)<html")
        job = self.cli("demo", "--offline", "--quality", "draft")
        job_id = job["id"]
        self.assertRegex(job_id, r"^[a-zA-Z0-9_-]+$")
        for _ in range(200):
            result = self.cli("jobs", "show", "--id", job_id)
            if result["state"] not in {"queued", "running", "waiting"}:
                break
            time.sleep(0.25)
        self.assertEqual(result["state"], "succeeded", result)
        qa = self.cli("qa", "--id", job_id)
        self.assertTrue(qa)
        all_projects = self.cli("projects", "list")
        self.assertTrue(all_projects["projects"])
        pid = all_projects["projects"][0]["id"]
        captions = self.cli("captions", "show", "--id", pid)
        track = {"sourceHash": captions["sourceHash"], "cues": captions["generated"]}
        track["cues"][0]["text"] = "မင်္ဂလာပါ Studio"
        edit = Path(self.temp.name) / "caption track.json"
        edit.write_text(json.dumps(track, ensure_ascii=False), encoding="utf-8")
        self.cli("captions", "apply", "--id", pid, "--revision", str(captions["revision"]), "--file", str(edit))
        all_projects = self.cli("projects", "list")
        self.launch("stop")
        self.launch("start", "--no-browser")
        self.assertEqual(all_projects, self.cli("projects", "list"))
        restored = self.cli("captions", "show", "--id", pid)
        self.assertEqual(restored["track"]["cues"][0]["text"], "မင်္ဂလာပါ Studio")
        self.assertEqual(self.cli("jobs", "show", "--id", job_id)["state"], "succeeded")
        self.launch("stop")
        self.assertFalse(marker.exists())
        # On Windows this throws sharing violation if stop returned at socket
        # shutdown instead of after the server released its open log handle.
        log = Path(self.temp.name) / "logs" / f"studio-{self.port}.log"
        log.unlink()


    def test_portable_snapshot_via_cli_into_a_new_install(self):
        self.launch("start", "--no-browser")
        transfer = Path(self.temp.name).resolve() / "Portable transfer မြန်မာ"
        transfer.mkdir()
        approved = json.dumps([str(transfer)], ensure_ascii=False)
        (Path(self.temp.name) / "config" / "import-roots.json").write_text(approved, encoding="utf-8")
        project = self.cli("project", "create", "--file", str(ROOT / "examples" / "space.json"))
        output = transfer / "A Little Space.zip"
        args = ("project", "export", "--id", project["id"], "--revision", "1", "--out", str(output))
        result = self.cli(*args)
        self.assertEqual(result["size"], output.stat().st_size)
        self.assertNotEqual(self.invoke("apps.api.cli", *args, check=False).returncode, 0)
        self.launch("stop")
        destination = Path(self.temp.name) / "fresh data"
        self.env["STUDIO_DATA_ROOT"] = str(destination)
        self.launch("start", "--no-browser")
        (destination / "config" / "import-roots.json").write_text(approved, encoding="utf-8")
        copied = self.cli("project", "import", "--file", str(output))
        new_id = copied["project"]["id"]
        self.assertNotEqual(project["id"], new_id)
        self.launch("stop")
        self.launch("start", "--no-browser")
        self.assertEqual(self.cli("project", "show", "--id", new_id)["episode"], project["episode"])


if __name__ == "__main__":
    main(verbosity=2)
