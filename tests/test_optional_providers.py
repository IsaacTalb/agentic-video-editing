import base64
from concurrent.futures import ThreadPoolExecutor
import io
import os
import tempfile
from threading import Event
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from integrations.gemini.tts import Casting, OutcomeUnknown, Speech, SpeechError, validate_cast
from integrations.whisper.captions import Cue, export, line_cues, local_transcribe


def mock_audio():
    file = io.BytesIO()
    with wave.open(file, "wb") as dest:
        dest.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
        dest.writeframes(b"\x04\x01" * 12000)
    return {"status": "completed", "steps": [{"type": "model_output", "content": [
        {"type": "audio", "mime_type": "audio/wav", "data": base64.b64encode(file.getvalue()).decode()}
    ]}]}


class GeminiTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / "ledger.sqlite3"
        self.calls = []

    def speak(self, key, payload):
        self.calls.append(payload)
        return mock_audio()

    def test_voice_count(self):
        for count in (1, 2, 3):
            validate_cast({slot: Casting("Kore") for slot in range(1, count + 1)})
        with self.assertRaises(ValueError):
            validate_cast({4: Casting("Kore")})

    @patch.dict(os.environ, {"GEMINI_API_KEY": "fixture-only"})
    def test_cache_offline_budget_direction_and_real_format(self):
        provider = Speech(self.db, enabled=True, daily_limit=2, transport=self.speak)
        one = provider.synthesize("မင်္ဂလာပါ", Casting("Kore", "my"), allow_network=True)
        with wave.open(io.BytesIO(one.editing_wav), "rb") as wav:
            self.assertEqual((wav.getframerate(), wav.getnframes()), (48000, 24000))
        self.assertFalse(one.cached)
        self.assertEqual(one.duration_seconds, 0.5)
        self.assertEqual(len(one.activity), 25)
        offline = Speech(self.db, transport=self.speak)
        self.assertTrue(offline.synthesize("မင်္ဂလာပါ", Casting("Kore", "my")).cached)
        self.assertEqual(len(self.calls), 1)
        first = self.calls[0]
        self.assertFalse(first["store"])
        self.assertEqual(first["generation_config"]["speech_config"], [{"voice": "Kore"}])
        two = provider.synthesize("မင်္ဂလာပါ", Casting("Kore", "my", "quieter"), allow_network=True)
        self.assertNotEqual(two.cache_key, one.cache_key)
        with self.assertRaisesRegex(SpeechError, "budget"):
            provider.synthesize("A different line", Casting("Puck"), allow_network=True)
        self.assertEqual(len(self.calls), 2)

    @patch.dict(os.environ, {"GEMINI_API_KEY": "fixture-only"})
    def test_out_of_order_two_and_three_voice_calls_and_duplicate_reservation(self):
        first_running, unblock = Event(), Event()
        def reorder(key, payload):
            self.calls.append(payload)
            content = payload["input"][0]["content"][0]
            if content["text"] == "first":
                first_running.set()
                if not unblock.wait(5):
                    raise TimeoutError()
            return mock_audio()
        provider = Speech(self.db, enabled=True, daily_limit=3, transport=reorder)
        first_voice, second_voice, third_voice = Casting("Kore"), Casting("Puck"), Casting("Aoede")
        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(provider.synthesize, "first", first_voice, allow_network=True)
            self.assertTrue(first_running.wait(5))
            try:
                with self.assertRaises(OutcomeUnknown):
                    provider.synthesize("first", first_voice, allow_network=True)
                second = pool.submit(provider.synthesize, "second", second_voice, allow_network=True).result(5)
            finally:
                unblock.set()
            first = first.result(5)
        third = provider.synthesize("first", third_voice, allow_network=True)
        self.assertNotEqual(first.cache_key, third.cache_key)
        self.assertNotEqual(first.cache_key, second.cache_key)
        self.assertEqual({call["generation_config"]["speech_config"][0]["voice"] for call in self.calls},
                         {"Kore", "Puck", "Aoede"})

    @patch.dict(os.environ, {}, clear=True)
    def test_owner_gate_and_credentials(self):
        with self.assertRaisesRegex(SpeechError, "disabled"):
            Speech(self.db, transport=self.speak).synthesize("Hi", Casting("Kore"), allow_network=True)
        with self.assertRaisesRegex(SpeechError, "GEMINI_API_KEY"):
            Speech(self.db, enabled=True, daily_limit=1, transport=self.speak).synthesize(
                "Hi", Casting("Kore"), allow_network=True)
        self.assertEqual(self.calls, [])

    @patch.dict(os.environ, {"GEMINI_API_KEY": "fixture-only"})
    def test_bad_audio_never_repeats_request_after_restart(self):
        def broken(key, payload):
            self.calls.append(payload)
            return {"status": "completed", "steps": []}
        for _ in range(2):
            with self.assertRaises(OutcomeUnknown):
                Speech(self.db, enabled=True, daily_limit=3, transport=broken).synthesize(
                    "Hi", Casting("Kore"), allow_network=True)
        self.assertEqual(len(self.calls), 1)


class CaptionsTest(unittest.TestCase):
    def test_unicode_and_exact_start_end(self):
        cues = line_cues([Cue(0, 1000, "Hey မြန်မာ"), Cue(1000, 2000, "Pip & Rue")], 2000)
        self.assertEqual((cues[0].words[0].start_ms, cues[-1].words[-1].end_ms), (0, 2000))
        self.assertIn("Hey မြန်မာ", export(cues, 2000, approximate=True, format="srt"))
        self.assertIn("Pip &amp; Rue", export(cues, 2000, approximate=True, format="vtt"))
        self.assertIn('"approximate": true', export(cues, 2000, approximate=True, format="json"))
        with self.assertRaises(ValueError):
            line_cues([Cue(0, 1000, "One"), Cue(999, 1200, "Two")], 2000)

    def test_local_model_no_download_and_word_timing(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            audio = base / "အ.txt"
            audio.touch()
            kwargs_seen = []
            def factory(path, **kwargs):
                kwargs_seen.append(kwargs)
                return SimpleNamespace(transcribe=lambda *_, **__: (
                    [SimpleNamespace(start=0.2, end=0.9, text=" hello",
                     words=[SimpleNamespace(start=0.2, end=0.8, word=" hello")])],
                    SimpleNamespace(duration=1.0)))
            with self.assertRaises(FileNotFoundError):
                local_transcribe(audio, base, model_factory=factory)
            for name in ("model.bin", "config.json", "tokenizer.json", "preprocessor_config.json"):
                (base / name).touch()
            cues, duration = local_transcribe(audio, base, model_factory=factory)
            self.assertEqual(kwargs_seen, [dict(device="cpu", compute_type="int8", local_files_only=True)])
            self.assertEqual(duration, 1000)
            self.assertEqual(cues[0].words[0].start_ms, 200)
            with self.assertRaises(InterruptedError):
                local_transcribe(audio, base, cancel=lambda: True, model_factory=factory)


class ScultaTest(unittest.TestCase):
    def test_compiler_accepts_only_primitive_parameters(self):
        from integrations.sculta.props import compile_recipe
        token = {"kind": "token", "dimensionsMm": [50, 50, 12], "colorRgb": [255, 128, 0]}
        self.assertIn("cyl(25.0, 12)", compile_recipe(token))
        for bad in ({**token, "file": "../elsewhere"}, {**token, "kind": "load()"},
                    {**token, "dimensionsMm": [40, 50, 20]},
                    {**token, "dimensionsMm": [50, 50, True]},
                    {**token, "colorRgb": [-1, 128, 0]}):
            with self.assertRaises(ValueError):
                compile_recipe(bad)

    @unittest.skipUnless(os.environ.get("STUDIO_TEST_SCULTA") == "1", "explicit pinned Sculta smoke")
    def test_real_pinned_wasm_creates_token_and_preview(self):
        from integrations.sculta.props import generate, inspect_glb
        recipe = {"kind": "token", "dimensionsMm": [50, 50, 12], "colorRgb": [255, 128, 0]}
        with tempfile.TemporaryDirectory() as root:
            output = Path(root) / "Token ø with space"
            receipt = generate(recipe, output)
            self.assertEqual(receipt["sculta"], "0.4.7")
            self.assertEqual(receipt["primitiveCount"], 1)
            self.assertEqual(inspect_glb(output / "prop.glb")["primitiveCount"], 1)
            self.assertTrue((output / "preview.png").read_bytes().startswith(b"\x89PNG"))
            self.assertTrue((output / "recipe.json").is_file())
            with self.assertRaises(FileExistsError):
                generate(recipe, output)
