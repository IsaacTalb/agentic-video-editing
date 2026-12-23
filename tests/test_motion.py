import json
import tempfile
import unittest
import wave
from pathlib import Path

from integrations.motion.render import ROOT, check_motion, cue_sample, load, plan
from integrations.gemini import cli, tts


class MotionTests(unittest.TestCase):
    def setUp(self):
        self.shots = load(ROOT / "examples/cube-shots.json")

    def test_bilingual_script_matches_shot_count(self):
        lines = cli._load(ROOT / "examples/voice/cube-my-en.json", tts.MODEL)
        self.assertEqual(len(lines), len(self.shots))
        self.assertEqual([line.casting.language for line in lines], ["my-MM", "en-US"] * 2)
        timeline, mix = plan(self.shots)
        self.assertEqual(timeline[-1]["end"], 355200)
        self.assertTrue(any(mix))

    def test_take_boundaries_do_not_round_to_frames(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "manifest.json"
            takes = []
            for i, length in enumerate([12401, 15113], 1):
                name = f"line-{i:03}.wav"
                with wave.open(str(path.parent / name), "wb") as audio:
                    audio.setparams((1, 2, 48000, 0, "NONE", ""))
                    audio.writeframes(bytes([i, 1]) * length)
                takes.append(dict(line=i, file=name, duration_seconds=round(length/48000, 6)))
            shots = [dict(s, sfx=None) for s in self.shots[:2]]
            path.write_text(json.dumps(dict(state="complete", takes=takes)))
            timeline, mix = plan(shots, path)
            self.assertEqual(timeline[1]["start"], 12401)
            self.assertEqual(len(mix), 27514)
            self.assertEqual(list(mix[12400:12402]), [257, 258])
            for change in [dict(file="../other.wav"), dict(line=1), dict(duration_seconds=1), dict(sha256="bad")]:
                bad = [takes[0], dict(takes[1], **change)]
                path.write_text(json.dumps(dict(state="complete", takes=bad)))
                with self.assertRaises(ValueError):
                    plan(shots, path)

    def test_motion_and_cue_edges(self):
        with self.assertRaises(ValueError):
            check_motion([bytes([100]*100)]*29 + [bytes([130]*100)])
        with self.assertRaises(ValueError):
            check_motion([bytes(99) + bytes([255])]*10)
        item = dict(start=1, end=48000, beat={"hit": .999})
        self.assertEqual(cue_sample(item), 46400)
        item["beat"]["hit"] = 0
        self.assertEqual(cue_sample(item), 1600)

    def test_reject_unknown_or_unbounded_cues(self):
        for change in [dict(scene="code"), dict(hit=-1), dict(seconds=0), dict(sfx="file.wav")]:
            with self.assertRaises(ValueError):
                plan([dict(self.shots[0], **change)])
        with self.assertRaises(ValueError):
            plan([dict(self.shots[0], seconds=30)] * 5)
