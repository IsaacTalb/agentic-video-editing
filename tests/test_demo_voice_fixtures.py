import array
import json
from pathlib import Path
import sys
import unittest

from integrations.ffmpeg.bundled_voice import bundled_line_pcm


class DemoVoiceFixtureTests(unittest.TestCase):
    def test_every_stock_line_has_a_nonempty_fitting_offline_take(self):
        episode = json.loads(Path("examples/space.json").read_text(encoding="utf-8"))
        slots = {part["id"]: part["voiceSlot"] for part in episode["cast"]}
        measured = []
        for shot in episode["shots"]:
            for line in shot["lines"]:
                pcm = bundled_line_pcm(line["text"], slots[line["speaker"]])
                self.assertIsNotNone(pcm)
                vals = array.array("h")
                vals.frombytes(pcm)
                if sys.byteorder != "little":
                    vals.byteswap()
                self.assertGreater(len(vals), 14_000)
                self.assertLess(len(vals), 69_000)
                self.assertGreater(max(map(abs, vals)), 1_000)
                measured.append(pcm)
        self.assertEqual(len(measured), 4)
        self.assertEqual(len(set(measured)), 4)

    def test_changed_lines_and_wrong_slots_never_reuse_the_wrong_take(self):
        self.assertIsNone(bundled_line_pcm("You said you needed space.", 2))
        self.assertIsNone(bundled_line_pcm("You did keep the box, right?", 2))
