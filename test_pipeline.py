import importlib.util
import pathlib
import tempfile
import unittest
from unittest.mock import patch
import wave

ROOT = pathlib.Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("istwa_main", ROOT / "main.py")
app = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(app)


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.script = {
            "title": "Tès",
            "character_bible": "A consistent 3D animated character wearing a red shirt.",
            "scenes": [
                {"text": "Premye sèn nan.", "image_prompt": "Historical illustration"},
                {"text": "Dezyèm sèn nan.", "image_prompt": "Haiti landscape"},
                {"text": "Twazyèm sèn nan.", "image_prompt": "Educational art"},
                {"text": "Dènye sèn nan?", "image_prompt": "History art"},
            ],
            "caption": "Yon deskripsyon.",
            "hashtags": ["#Istwa"],
        }


    def test_gemini_api_is_disabled_by_default_even_when_key_exists(self):
        with patch.object(app, "GEMINI_API_KEY", "test-key"), patch.dict("os.environ", {}, clear=True):
            self.assertFalse(app.gemini_api_enabled())

    def test_gemini_api_requires_explicit_opt_in(self):
        with patch.object(app, "GEMINI_API_KEY", "test-key"), patch.dict("os.environ", {"USE_GEMINI_API": "true"}, clear=True):
            self.assertTrue(app.gemini_api_enabled())

    def test_gemini_api_stays_disabled_without_key(self):
        with patch.dict("os.environ", {"USE_GEMINI_API": "true"}, clear=True):
            self.assertFalse(app.gemini_api_enabled())

    def test_validate_script_accepts_four_scenes(self):
        result = app.validate_script(self.script)
        self.assertEqual(len(result["scenes"]), 4)
        self.assertEqual(result["title"], "Tès")
        self.assertEqual(result["character_bible"], "A consistent 3D animated character wearing a red shirt.")

    def test_validate_script_rejects_missing_image_prompt(self):
        bad = dict(self.script)
        bad["scenes"] = [dict(scene) for scene in self.script["scenes"]]
        bad["scenes"][0]["image_prompt"] = ""
        with self.assertRaises(ValueError):
            app.validate_script(bad)

    def test_narration_length_accepts_one_three_and_five_minutes(self):
        for minutes, words in ((1, 120), (3, 360), (5, 600)):
            scenes = [{"text": " ".join(["mo"] * words), "image_prompt": "image"}]
            self.assertEqual(app.validate_narration_length(scenes, minutes), words)

    def test_narration_length_rejects_too_short_script(self):
        scenes = [{"text": "mo " * 20, "image_prompt": "image"}]
        with self.assertRaises(ValueError):
            app.validate_narration_length(scenes, 1)

    def test_narration_length_rejects_unsupported_duration(self):
        scenes = [{"text": "mo " * 120, "image_prompt": "image"}]
        with self.assertRaises(ValueError):
            app.validate_narration_length(scenes, 2)

    def test_scene_durations_match_audio_clips(self):
        durations = app.validate_scene_durations(self.script["scenes"], [3.1, 4.2, 5.3, 6.4])
        self.assertEqual(durations, [3.1, 4.2, 5.3, 6.4])

    def test_scene_durations_reject_wrong_scene_count(self):
        with self.assertRaises(ValueError):
            app.validate_scene_durations(self.script["scenes"], [2, 3])

    def test_scene_durations_reject_non_positive_values(self):
        with self.assertRaises(ValueError):
            app.validate_scene_durations(self.script["scenes"], [2, 3, 4, 0])

    def test_scene_durations_sum_to_video_length(self):
        durations = app.allocate_durations(self.script["scenes"], 55)
        self.assertAlmostEqual(sum(durations), 55, places=5)
        self.assertTrue(all(value > 0 for value in durations))

    def test_gemini_pcm_is_wrapped_as_wav(self):
        with tempfile.TemporaryDirectory() as directory:
            target = pathlib.Path(directory) / "voice.wav"
            pcm = b"\x00\x00" * 24000
            with patch.object(app, "run", return_value="1.0"):
                duration = app.save_gemini_audio(pcm, "audio/L16", target)
            self.assertEqual(duration, 1.0)
            with wave.open(str(target), "rb") as audio:
                self.assertEqual(audio.getframerate(), 24000)
                self.assertEqual(audio.getnchannels(), 1)
                self.assertEqual(audio.getnframes(), 24000)

    def test_render_validation_accepts_valid_portrait_video(self):
        metadata = {
            "streams": [
                {"codec_type": "video", "width": 720, "height": 1280, "duration": "60.0"},
                {"codec_type": "audio", "duration": "60.2"},
            ],
            "format": {"duration": "60.2"},
        }
        with patch.object(app, "run", return_value=__import__("json").dumps(metadata)):
            result = app.validate_rendered_video("video.mp4", require_audio=True)
        self.assertTrue(result["has_audio"])
        self.assertEqual(result["video_duration"], 60.0)

    def test_render_validation_rejects_missing_audio(self):
        metadata = {
            "streams": [{"codec_type": "video", "width": 720, "height": 1280, "duration": "60"}],
            "format": {"duration": "60"},
        }
        with patch.object(app, "run", return_value=__import__("json").dumps(metadata)):
            with self.assertRaises(RuntimeError):
                app.validate_rendered_video("video.mp4", require_audio=True)

    def test_render_validation_rejects_audio_video_drift(self):
        metadata = {
            "streams": [
                {"codec_type": "video", "width": 720, "height": 1280, "duration": "60"},
                {"codec_type": "audio", "duration": "62"},
            ],
            "format": {"duration": "62"},
        }
        with patch.object(app, "run", return_value=__import__("json").dumps(metadata)):
            with self.assertRaises(RuntimeError):
                app.validate_rendered_video("video.mp4", require_audio=True)

    def test_srt_is_written_with_kreyol_text(self):
        with tempfile.TemporaryDirectory() as directory:
            target = pathlib.Path(directory) / "captions.srt"
            app.write_srt(self.script["scenes"], [2, 2, 2, 2], target)
            content = target.read_text(encoding="utf-8")
            self.assertIn("Premye sèn nan.", content)
            self.assertIn("00:00:06,000 --> 00:00:08,000", content)


class VideoProviderCostTests(unittest.TestCase):
    def test_wan_fal_5b_estimates_one_minute_without_api_calls(self):
        from video_providers import estimate_cost
        estimate = estimate_cost("wan_fal_5b", 1)
        self.assertEqual(estimate["estimated_clips"], 12)
        self.assertEqual(estimate["estimated_usd"], 1.8)
        self.assertFalse(estimate["api_calls_made"])
        self.assertFalse(estimate["payment_triggered"])

    def test_ltx_fast_estimates_three_minutes(self):
        from video_providers import estimate_cost
        estimate = estimate_cost("ltx_2_3_fast", 3)
        self.assertEqual(estimate["estimated_usd"], 5.4)
        self.assertIsNone(estimate["estimated_clips"])

    def test_a14b_estimates_five_minutes(self):
        from video_providers import estimate_cost
        estimate = estimate_cost("wan_fal_a14b", 5)
        self.assertEqual(estimate["estimated_usd"], 24.0)

    def test_unpriced_provider_is_not_assigned_a_fake_cost(self):
        from video_providers import estimate_cost
        with self.assertRaises(ValueError):
            estimate_cost("kling", 1)

    def test_unsupported_duration_is_rejected(self):
        from video_providers import estimate_cost
        with self.assertRaises(ValueError):
            estimate_cost("ltx_2_3_fast", 2)


if __name__ == "__main__":
    unittest.main()
