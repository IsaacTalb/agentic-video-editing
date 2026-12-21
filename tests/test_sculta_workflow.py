import contextlib
from hashlib import sha256
import io
import json
import os
import struct
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from integrations.sculta import cli
from integrations.sculta.props import KINDS, compile_recipe, generate


class ScultaWorkflowTest(unittest.TestCase):
    def test_presets_compile_to_closed_set_of_primitives(self):
        expected = {"box": "box(155, 85, 28)", "token": "cyl(39.0, 10)",
                    "sphere": "sphere(46.0)", "cone": "cone(40.0, 0, 120)",
                    "ring": "torus(49.0, 11.0)"}
        for kind in KINDS:
            with self.subTest(kind=kind):
                self.assertIn(expected[kind], compile_recipe(cli.load_recipe(cli.RECIPES / f"{kind}.json")))

    def test_validate_calls_no_provider_and_rejects_duplicate_fields(self):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr), patch.object(cli, "generate") as provider:
            self.assertEqual(cli.main(["validate", "--preset", "ring", "--json"]), 0)
            with tempfile.TemporaryDirectory() as directory:
                recipe = Path(directory) / "recipe.json"
                recipe.write_text('{"kind":"sphere","kind":"box","dimensionsMm":[5,5,5],"colorRgb":[0,0,0]}')
                self.assertEqual(cli.main(["validate", "--recipe", str(recipe)]), 1)
            provider.assert_not_called()
        self.assertTrue(json.loads(stdout.getvalue())["valid"])
        self.assertIn("Duplicate JSON field", stderr.getvalue())

    def test_bad_geometry_is_rejected_before_output(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "new"
            for kind, dims in (("ring", [60, 60, 30]), ("cone", [60, 62, 5]), ("sphere", [40, 50, 40])):
                with self.subTest(kind=kind), self.assertRaises(ValueError):
                    generate({"kind": kind, "dimensionsMm": dims, "colorRgb": [0, 0, 0]}, output)
            self.assertFalse(output.exists())

    @unittest.skipUnless(os.environ.get("STUDIO_TEST_SCULTA") == "1", "explicit pinned Sculta smoke")
    def test_real_preset_glbs_are_reusable_in_media(self):
        from fastapi.testclient import TestClient
        from apps.api.main import app

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            env = {"STUDIO_DATA_ROOT": str(root / "data"), "STUDIO_PORT": "18790"}
            origin = "http://127.0.0.1:18790"
            with patch.dict(os.environ, env), TestClient(app, base_url=origin) as client:
                headers = {"Origin": origin, "X-Studio-CSRF": client.get("/api/session").json()["csrf"]}
                for kind in KINDS:
                    with self.subTest(kind=kind):
                        output = root / f"{kind} ø output"
                        with contextlib.redirect_stdout(io.StringIO()):
                            self.assertEqual(cli.main(["generate", "--preset", kind, "--out", str(output), "--json"]), 0)
                        receipt = json.loads((output / "receipt.json").read_text(encoding="utf-8"))
                        glb = (output / "prop.glb").read_bytes()
                        preview = (output / "preview.png").read_bytes()
                        self.assertEqual(receipt["kind"], kind)
                        self.assertEqual(receipt["sha256"], sha256(glb).hexdigest())
                        self.assertEqual(receipt["previewSha256"], sha256(preview).hexdigest())
                        self.assertTrue(preview.startswith(b"\x89PNG"))
                        self.assertEqual(receipt["previewPixels"], [512, 512])
                        if kind == "ring":
                            chunk_size = struct.unpack_from("<I", glb, 12)[0]
                            model = json.loads(glb[20:20 + chunk_size])
                            primitive = model["meshes"][0]["primitives"][0]
                            points = model["accessors"][primitive["attributes"]["POSITION"]]
                            # Sculta exports Y-up, so compare dimensions without ordering.
                            dimensions = [round(b - a, 3) for a, b in zip(points["min"], points["max"])]
                            self.assertCountEqual(dimensions, [0.12, 0.12, 0.022])
                            color = model["materials"][primitive["material"]]["pbrMetallicRoughness"]["baseColorFactor"]
                            self.assertGreater(color[2], color[0])
                            self.assertGreater(color[0], color[1])
                        response = client.post("/api/media", headers=headers, data={"category": "prop"},
                                               files={"file": (f"{kind}.glb", glb, "model/gltf-binary")})
                        self.assertEqual(response.status_code, 201, response.text)
                        self.assertEqual(response.json()["sha256"], receipt["sha256"])
                        self.assertEqual(client.get(f'/api/media/{response.json()["id"]}/file').content, glb)
                self.assertEqual(len(client.get("/api/media?category=prop").json()["media"]), len(KINDS))
