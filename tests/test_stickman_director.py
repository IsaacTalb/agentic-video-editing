import copy
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch
import wave

from fastapi.testclient import TestClient
from PIL import ImageChops

from apps.api.main import app
from integrations.ffmpeg.illustrate import draw_frame
from integrations.ffmpeg.render import (RenderError, _has_flite, _stickman_speech, build_plan)

BASE = "http://127.0.0.1:18790"
SAMPLE = json.loads((Path(__file__).resolve().parents[1]/"examples"/"stickman.json").read_text(encoding="utf-8"))
FFMPEG = shutil.which("ffmpeg")
FFPROBE = shutil.which("ffprobe")


class StickmanRecipeTests(unittest.TestCase):
    def test_styles_motion_and_cue_anchors(self):
        e = copy.deepcopy(SAMPLE)
        plan = build_plan(e)
        self.assertEqual(plan[0]["cues"][0]["at"], 8)
        self.assertEqual(plan[2]["cues"][0]["at"], plan[2]["start"]+24)
        images = []
        for style in ("stickman-whiteboard", "stickman-neon"):
            e["environment"] = style
            for shot, timing in zip(e["shots"], plan, strict=True):
                start = draw_frame(e, shot, timing, 0, 360, 640)
                same = draw_frame(e, shot, timing, 0, 360, 640)
                other = draw_frame(e, shot, timing, 11, 360, 640)
                self.assertEqual(start.tobytes(), same.tobytes())
                self.assertIsNotNone(ImageChops.difference(start.crop((45,240,315,480)), other.crop((45,240,315,480))).getbbox())
            images.append(start)
        self.assertNotEqual(images[0].getpixel((5,5)), images[1].getpixel((5,5)))

    def test_rejects_unapproved_animation_inputs(self):
        for mutate in (
            lambda e: e["shots"][0].update(action="javascript"),
            lambda e: e["shots"][0].update(prop="custom"),
            lambda e: e["cast"][0].update(character="offscreen"),
            lambda e: e["cast"][0].update(character="demo-teal"),
            lambda e: e["shots"][0]["cues"][0].update(event="land"),
        ):
            with self.subTest(mutate=mutate):
                recipe = copy.deepcopy(SAMPLE)
                mutate(recipe)
                with self.assertRaises(RenderError):
                    build_plan(recipe)

    @unittest.skipUnless(FFMPEG, "FFmpeg required")
    def test_flite_uses_text_file_without_executing_script_and_only_if_fits(self):
        with tempfile.TemporaryDirectory() as temporary:
            work = Path(temporary)
            if not _has_flite(FFMPEG,work,None):
                self.skipTest("This FFmpeg build omits optional Flite.")
            phrase = "Try a quick cut. Hello!"
            pcm = _stickman_speech(FFMPEG, work, {"text":phrase,"slot":1}, 115_200, None)
            self.assertIsNotNone(pcm)
            self.assertEqual((work/"voice-text.txt").read_text(encoding="ascii"), phrase)
            self.assertIsNone(_stickman_speech(FFMPEG, work, {"text":"မင်္ဂလာပါ","slot":1}, 96_000, None))
            self.assertIsNone(_stickman_speech(FFMPEG, work, {"text":phrase,"slot":1}, 48, None))


@unittest.skipUnless(FFMPEG and FFPROBE, "FFmpeg & ffprobe required")
class StickmanApiRenderTests(unittest.TestCase):
    def test_reviewed_revision_queue_renders_original_voice_captions_effects(self):
        with tempfile.TemporaryDirectory(prefix="stickman fixture ") as root:
            with patch.dict("os.environ", {"STUDIO_DATA_ROOT":root,"STUDIO_PORT":"18790"}):
                with TestClient(app, base_url=BASE) as studio:
                    auth = {"Origin":BASE,"X-Studio-CSRF":studio.get("/api/session").json()["csrf"]}
                    fixture = studio.get("/api/examples/stickman")
                    self.assertEqual(fixture.status_code, 200, fixture.text)
                    e = fixture.json()
                    e["environment"]="stickman-neon"
                    create = studio.post("/api/projects", json=e, headers=auth)
                    self.assertEqual(create.status_code, 201, create.text)
                    project = create.json()
                    q = studio.post("/api/jobs",headers=auth,json={
                        "projectId":project["id"],"revision":project["revision"],"quality":"draft","idempotencyKey":"stickman-portrait",
                    })
                    self.assertEqual(q.status_code,202,q.text)
                    endpoint = "/api/jobs/"+q.json()["id"]
                    for _ in range(600):
                        state = studio.get(endpoint).json()
                        if state["state"] not in ("queued","running","waiting"):
                            break
                        time.sleep(.1)
                    self.assertEqual(state["state"],"succeeded",state)
                    qa = studio.get(endpoint+"/files/qa.json").json()
                    self.assertEqual((qa["width"], qa["height"], qa["fps"]), (360,640,12))
                    self.assertEqual(qa["syntheticSpeechLines"], 3)
                    self.assertEqual(qa["timingToneLines"], 0)
                    self.assertEqual(qa["visualRecipe"],"stickman-neon")
                    self.assertIn("Then make it move",studio.get(endpoint+"/files/captions.srt").text)
                    path = Path(root)/"native-stickman-fixture.mp4"
                    path.write_bytes(studio.get(endpoint+"/files/final.mp4").content)
                    streams = json.loads(subprocess.check_output([FFPROBE,"-v","error","-of","json","-show_streams",str(path)],timeout=10))["streams"]
                    self.assertEqual({s["codec_type"] for s in streams},{"video","audio","subtitle"})
                    for name in ("dialogue.wav","sfx.wav"):
                        wav = Path(root)/name
                        wav.write_bytes(studio.get(endpoint+"/files/"+name).content)
                        with wave.open(str(wav),"rb") as audio:
                            self.assertEqual(audio.getframerate(),48000)
                            self.assertGreater(len(set(audio.readframes(audio.getnframes()))),25)
