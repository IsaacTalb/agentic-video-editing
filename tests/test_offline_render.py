import copy
import json
from pathlib import Path
import shutil
import tempfile
import unittest
import wave

from PIL import ImageChops

from integrations.ffmpeg.illustrate import draw_frame
from integrations.ffmpeg.render import (ARTIFACTS, RATE, RenderCancelled, RenderError,
                                        build_plan, render_episode)

ROOT = Path(__file__).resolve().parents[1]


def example(name="space.json"):
    return json.loads((ROOT/"examples"/name).read_text(encoding="utf-8"))


class OfflinePlanTests(unittest.TestCase):
    def test_fixtures_use_known_recipes_with_absolute_time_and_same_draft_duration(self):
        for name in ("space.json", "gear.json", "three-voices.json"):
            with self.subTest(name=name):
                shots = build_plan(example(name))
                self.assertGreater(shots[-1]["end"], 0)
                prev = 0
                for plan in shots:
                    self.assertEqual(plan["start"],prev)
                    self.assertEqual((plan["end"]-prev)%2,0)
                    for line in plan["lines"]:
                        self.assertGreaterEqual(line["start"],plan["start"])
                        self.assertLessEqual(line["end"],plan["end"])
                    prev=plan["end"]
        drop = build_plan(example())[1]
        self.assertEqual(drop["cues"][0]["at"],drop["impactFrame"])
        self.assertEqual([l["slot"] for l in build_plan(example("three-voices.json"))[0]["lines"]],[1,2,3])

    def test_cinematic_frames_are_deterministic_distinct_and_animated(self):
        e=example()
        shots=e["shots"]
        plan=build_plan(e)
        self.assertEqual(plan[-1]["end"],206)
        frames=[draw_frame(e,s,p,f,360,640) for s,p,f in zip(shots,plan,[14,18,42])]
        repeat=draw_frame(e,shots[1],plan[1],18,360,640)
        self.assertEqual(frames[1].tobytes(),repeat.tobytes())
        for first,second in zip(frames,frames[1:]):
            difference=ImageChops.difference(first,second).getbbox()
            self.assertGreater(difference[2]-difference[0],300)
            self.assertGreater(difference[3]-difference[1],300)
        later=draw_frame(e,shots[1],plan[1],26,360,640)
        self.assertIsNotNone(ImageChops.difference(later.crop((120,290,240,450)),frames[1].crop((120,290,240,450))).getbbox())
        landscape=draw_frame(e,shots[2],plan[2],38,640,360)
        self.assertEqual(landscape.size,(640,360))

    def test_unknown_native_or_recipes_fail_visibly(self):
        for changes in ({"nativeTimeline": {"edited": True}}, {"fps":60}, {"environment":"unknown"}):
            with self.subTest(changes=changes):
                with self.assertRaises(RenderError):
                    build_plan({**example(),**changes})
        e=example()
        e["shots"][0]["action"]="unknown"
        with self.assertRaises(RenderError):
            build_plan(e)

    def test_timings_are_deterministic_and_only_changed_estimates_recalculate(self):
        e=example()
        b=copy.deepcopy(e)
        b["shots"][-1]["lines"][0]["text"] *= 3
        self.assertEqual(build_plan(e)[:2],build_plan(b)[:2])
        self.assertNotEqual(build_plan(e)[-1],build_plan(b)[-1])


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg & ffprobe required")
class OfflineMP4Tests(unittest.TestCase):
    def test_unicode_output_cancel_checkpoint_resume_full_decode_and_no_overwrite(self):
        e=example()
        progress=[]
        with tempfile.TemporaryDirectory(prefix="AVE demo သ test ") as out:
            root=Path(out)
            def should_cancel():
                return len(list(root.glob("checkpoints/*.sha256"))) >= 1
            with self.assertRaises(RenderCancelled):
                render_episode(e,"draft",root,cancelled=should_cancel,progress=progress.append)
            self.assertFalse((root/"qa.json").exists())
            self.assertFalse((root/"final.mp4").exists())
            self.assertEqual(len(list(root.glob("checkpoints/*.sha256"))),1)
            result=render_episode(e,"draft",root,progress=progress.append)
            self.assertEqual(result["status"],"passed")
            self.assertEqual(result["reusedShots"],1)
            self.assertEqual(result["masterFrames"],result["frames"]*2)
            self.assertEqual((result["width"],result["height"],result["fps"]),(360,640,12))
            # Different FFmpeg MP4 time bases round container duration slightly
            # differently; exact frame count and audio sample rate are separate checks.
            self.assertAlmostEqual(result["durationSeconds"],result["masterFrames"]/24,delta=0.001)
            self.assertGreater(result["captionCues"],0)
            self.assertLess(result["audioPeakDbfs"],-3)
            self.assertEqual(result["syntheticSpeechLines"],4)
            self.assertTrue(result["syntheticDialogue"])
            for name in ARTIFACTS:
                self.assertGreater((root/name).stat().st_size,0)
            with wave.open(str(root/"mix.wav"),"rb") as w:
                self.assertEqual(w.getframerate(),RATE)
                self.assertEqual(w.getnframes(),RATE*result["masterFrames"]//24)
            self.assertIn("You said you needed space",(root/"captions.srt").read_text(encoding="utf-8"))
            self.assertEqual(result,render_episode(e,"draft",root))
            with self.assertRaises(RenderError):
                render_episode(e,"final",root)

if __name__ == "__main__":
    unittest.main()
