"""Unit tests confirming all R4 capabilities remain intact alongside R1."""
from __future__ import annotations

from pathlib import Path
import queue
import unittest
from unittest.mock import patch

from riko import alarms, asr, cowatch, face_id, heartbeat, llm, sentry, telegram_bot, tools, viewer, vision_observer, voice_id

ROOT = Path(__file__).resolve().parents[2]


class TestR1R4Preservation(unittest.TestCase):
    def test_tools_function_definitions_and_detectors_intact(self):
        tool_names = {t["function"]["name"] for t in llm.FUNCTION_TOOLS}
        self.assertEqual(
            tool_names,
            {
                "play_youtube",
                "open_application",
                "search_internet",
                "control_system_media",
                "save_diary_fact",
                "look_through_camera",
                "check_calendar",
                "check_emails",
                "control_room_lighting",
                "trigger_avatar_action",
            },
        )

        self.assertIsNone(tools.detect_locomotion_command("can you walk?"), "Capability inquiry should not trigger action")

        self.assertTrue(tools.should_capture_screen("look at my screen"))
        self.assertFalse(tools.should_capture_camera("look at my screen"))
        self.assertTrue(tools.should_capture_camera("how do i look"))
        self.assertTrue(tools.should_search_web("weather in Tokyo"))

        with patch("subprocess.Popen") as mock_popen:
            res = tools.detect_and_open_app("open notepad")
            self.assertEqual(res, "Notepad")
            mock_popen.assert_called_once()

        with patch.object(viewer, "_clips", queue.Queue()):
            self.assertIn("walking", tools.detect_locomotion_command("walk around"))
            item = viewer._clips.get_nowait()
            self.assertEqual(item, {"command": "action", "action": "walk"})

        rps = tools.detect_minigame("rock paper scissors rock")
        self.assertIsNotNone(rps)

    def test_r4_subsystems_import_and_contracts(self):
        self.assertTrue(callable(voice_id.verify_speaker))
        self.assertTrue(callable(voice_id.has_enrolled_voice))
        self.assertTrue(callable(asr.transcribe))
        self.assertTrue(callable(vision_observer.start))
        self.assertTrue(callable(heartbeat.start))
        self.assertTrue(callable(cowatch.start_cowatch))
        self.assertTrue(callable(sentry.start_sentry))
        self.assertTrue(callable(telegram_bot.start_telegram_bridge))
        self.assertTrue(callable(face_id.identify_person_in_frame))

        with patch.object(alarms, "load_alarms", return_value=[]), \
             patch.object(alarms, "save_alarms") as mock_save:
            msg = alarms.set_timer_seconds(15, label="Unit Test")
            self.assertIn("15 seconds", msg)
            mock_save.assert_called_once()

    def test_wake_word_and_frontend_r4_locomotion_preserved(self):
        main_src = (ROOT / "main.py").read_text(encoding="utf-8")
        self.assertIn("require_wake_word", main_src)
        self.assertIn("wake_names", main_src)

        html = (ROOT / "client" / "index.html").read_text(encoding="utf-8")
        self.assertIn("@pixiv/three-vrm-animation@3.4.1", html)
        self.assertIn("VRMAnimationLoaderPlugin", html)
        self.assertIn("vrmaOwnsBones", html)
        self.assertIn("analyzePhonemes", html)
        self.assertIn("vrm.lookAt", html)
        for state in ("'walk'", "'sit'", "'dance'", "'stretch'", "'spin'", "'headpat'", "'poke'"):
            self.assertIn(state, html)

    def test_viewer_acoustic_reverb_window(self):
        import time
        viewer._is_speaking = False
        viewer._speech_end_time = 0.0
        viewer._last_spoke_time = time.monotonic()  # just stopped speaking
        self.assertTrue(viewer.is_playing(), "Should report is_playing=True during acoustic reverb window")
        self.assertLess(viewer.time_since_speech(), 0.5)

        # After decay expires
        viewer._last_spoke_time = time.monotonic() - 1.0
        self.assertFalse(viewer.is_playing(), "Should report is_playing=False after acoustic reverb clears")
        self.assertGreaterEqual(viewer.time_since_speech(), 1.0)

    def test_self_echo_rejection_in_transcribe(self):
        import time
        from unittest.mock import MagicMock
        with patch.object(viewer, "get_last_spoken_text", return_value="What is the first crazy idea you want me to pull off?"), \
             patch.object(viewer, "time_since_speech", return_value=1.5), \
             patch("riko.asr._whisper") as mock_whisper:
            mock_segment = MagicMock()
            mock_segment.text = "What is the first crazy idea you want me to pull off?"
            mock_whisper.transcribe.return_value = ([mock_segment], None)

            cfg = {"asr": "local", "asr_language": "en"}
            result = asr.transcribe(b"fake_wav_bytes_long_enough", cfg)
            self.assertEqual(result, "", "Transcribe must reject acoustic self-echo from Miso's own speech")

        # Test partial tail phrase with phonetic variation (e.g. "brilliant presence" -> "My brilliant present")
        with patch.object(viewer, "get_last_spoken_text", return_value="Back from the abyss already? Guess you missed my brilliant presence."), \
             patch.object(viewer, "time_since_speech", return_value=2.0), \
             patch("riko.asr._whisper") as mock_whisper:
            mock_segment = MagicMock()
            mock_segment.text = "My brilliant present."
            mock_whisper.transcribe.return_value = ([mock_segment], None)

            cfg = {"asr": "local", "asr_language": "en"}
            result = asr.transcribe(b"fake_wav_bytes_long_enough", cfg)
            self.assertEqual(result, "", "Transcribe must reject partial fuzzy echo like 'My brilliant present.'")

    def test_record_vad_imports_and_time_defined(self):
        self.assertTrue(hasattr(asr, "time"))
        self.assertTrue(callable(asr.record_vad))
        self.assertTrue(callable(asr.record))
        self.assertIn("wow.", asr.COMMON_HALLUCINATIONS)
        self.assertEqual(asr.SAMPLE_RATE, 16000)

    def test_avatar_pose_awareness(self):
        viewer._current_avatar_pose = "sit"
        self.assertEqual(viewer.get_current_avatar_pose(), "sit")
        viewer._current_avatar_pose = "idle"
        self.assertEqual(viewer.get_current_avatar_pose(), "idle")


if __name__ == "__main__":
    unittest.main()
