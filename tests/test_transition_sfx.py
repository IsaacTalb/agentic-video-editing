import contextlib
import io
import json
import math
import struct
import tempfile
import unittest
import wave
from pathlib import Path

from integrations.audio import cli


class TransitionSoundTests(unittest.TestCase):
    def test_pack_is_real_pcm_and_reproducible(self):
        with tempfile.TemporaryDirectory() as directory:
            one, two = Path(directory) / "one", Path(directory) / "two"
            manifest = cli.export(list(cli.SOUNDS.values()), one, manifest=True)
            cli.export(list(cli.SOUNDS.values()), two, manifest=True)
            self.assertEqual({r["name"] for r in manifest}, {
                "soft-click", "air-swish", "low-impact", "short-riser", "slice", "broken",
                "pieces", "happy", "sad", "enjoy", "excite", "wonder"})
            self.assertEqual(json.loads((one / "sfx-manifest.json").read_text())["sounds"], manifest)
            for record in manifest:
                with self.subTest(record=record["name"]):
                    path = one / record["file"]
                    self.assertEqual(path.read_bytes(), (two / record["file"]).read_bytes())
                    with wave.open(str(path), "rb") as wav:
                        self.assertEqual((wav.getnchannels(), wav.getsampwidth(), wav.getframerate()), (1, 2, 48000))
                        count = wav.getnframes()
                        self.assertEqual(count, round(48000 * record["duration"]))
                        frames = [sample for (sample,) in struct.iter_unpack("<h", wav.readframes(count))]
                    peak = max(map(abs, frames))
                    self.assertAlmostEqual(20 * math.log10(peak / 32767), -8, places=3)
                    self.assertEqual(frames[0], 0)
                    self.assertEqual(frames[-1], 0)
                    self.assertLess(record["anchor"], record["duration"])

    def test_cli_preserves_existing_files(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "low-impact.wav"
            path.write_bytes(b"owner media")
            with contextlib.redirect_stderr(io.StringIO()) as error:
                result = cli.main(["pack", "--out-dir", directory])
            self.assertEqual(result, 1)
            self.assertIn("Refusing to overwrite", error.getvalue())
            self.assertEqual(path.read_bytes(), b"owner media")
            self.assertEqual(list(Path(directory).iterdir()), [path])

    def test_json_lists_and_generates_one(self):
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(cli.main(["list", "--json"]), 0)
        self.assertEqual(len(json.loads(output.getvalue())["sounds"]), len(cli.SOUNDS))
        with tempfile.TemporaryDirectory() as directory:
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(cli.main(["generate", "--preset", "soft-click", "--out-dir", directory, "--json"]), 0)
            self.assertEqual(json.loads(output.getvalue())["sounds"][0]["name"], "soft-click")
            self.assertEqual(sorted(path.name for path in Path(directory).iterdir()), ["soft-click.wav"])
