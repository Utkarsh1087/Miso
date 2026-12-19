"""Unit tests for OpenAmika-inspired upgrades ported to Miso (vector memory, 69-emotion contract,
usage ledger, history_window, barge-in anchoring, MCP client, IoT scenes, preflight, and web control center).
"""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from riko import (
    config,
    iot_bridge,
    llm,
    mcp_client,
    memory,
    messengers,
    po_contract,
    preflight,
    tags,
    usage_ledger,
    vector_memory,
    web_pages,
)


class TestOpenAmikaUpgrades(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_root = Path(self.tmp.name)
        (self.tmp_root / "config").mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        self.tmp.cleanup()

    def test_69_emotion_contract_and_word_replacements(self):
        self.assertEqual(tags.normalize_emotion("bashful"), "flustered")
        self.assertEqual(tags.normalize_emotion("sarcastic"), "smug")
        self.assertEqual(tags.normalize_emotion("melancholy"), "sad")
        self.assertEqual(tags.normalize_emotion("nostalgic"), "sad")
        self.assertEqual(tags.normalize_emotion("sympathetic"), "caring")

        clean, pause_ms = po_contract.extract_pause_ms("Wait a second [pause:450ms] okay!")
        self.assertEqual(clean, "Wait a second  okay!")
        self.assertEqual(pause_ms, 450)

        replaced = po_contract.apply_word_replacements("Check the API and VRAM usage.")
        self.assertIn("A P I", replaced)
        self.assertIn("V RAM", replaced)

    def test_vector_memory_add_search_consolidate_and_wipe(self):
        with patch.object(vector_memory, "ROOT", self.tmp_root):
            vector_memory.add_memory_record("Utkarsh likes dark roast coffee and Arduino projects.", source="chat")
            vector_memory.add_memory_record("Tomorrow's dentist appointment is at 3 PM.", source="episode")
            hits = vector_memory.search_memories("coffee Arduino", top_k=2, min_score=0.05)
            self.assertTrue(len(hits) >= 1)
            self.assertIn("coffee", hits[0]["text"].lower())

            cons = vector_memory.consolidate_memories(level="10min")
            self.assertEqual(cons["count"], 2)
            self.assertIn("Arduino", cons["summary"])

            backup = vector_memory.wipe_memory_with_backup()
            self.assertTrue(Path(backup).exists())
            self.assertEqual(vector_memory.search_memories("coffee", top_k=2), [])

    def test_history_window_step_chunking_and_barge_in(self):
        turns = [{"role": "user", "content": f"msg {i}"} for i in range(23)]
        w1 = llm.history_window(turns, keep=12, step=4)
        w2 = llm.history_window(turns[:-1], keep=12, step=4)
        # Step chunking keeps start index aligned on step boundaries
        self.assertEqual(w1[0]["content"], w2[0]["content"])

        anchored = llm.format_barge_in_prompt("wait stop", my_partial="I was checking your")
        self.assertIn("I was checking your", anchored)
        self.assertIn("wait stop", anchored)

    def test_surface_react_and_usage_ledger(self):
        s_hi = llm.surface_react("hello", {})
        self.assertEqual(s_hi["mode"], "say+think")
        s_stop = llm.surface_react("wait stop", {})
        self.assertEqual(s_stop["mode"], "say")

        with patch.object(usage_ledger, "ROOT", self.tmp_root):
            rec = usage_ledger.record_usage("groq", "openai/gpt-oss-120b", prompt_tokens=1000, completion_tokens=200, latency_ms=320.5)
            self.assertEqual(rec["provider"], "groq")
            summary = usage_ledger.get_usage_summary()
            self.assertEqual(summary["totals"]["turns_count"], 1)
            self.assertGreater(summary["totals"]["cost_usd"], 0.0)

    def test_relationship_stages(self):
        st_low = memory.get_relationship_stage(10)
        self.assertEqual(st_low["name"], "Stranger")
        st_mid = memory.get_relationship_stage(40)
        self.assertEqual(st_mid["name"], "Friend")
        st_high = memory.get_relationship_stage(90)
        self.assertEqual(st_high["name"], "Soulmate")

    def test_mcp_client_and_iot_consent_gate(self):
        with patch.object(mcp_client, "ROOT", self.tmp_root), \
             patch.object(iot_bridge, "ROOT", self.tmp_root):
            cfg = {"enabled": False, "mcpServers": {"hermes": {"enabled": True, "url": "http://127.0.0.1:8642"}}}
            mcp_client.save_tools_config(cfg)
            err_job = mcp_client.dispatch_helper_ask("hermes", "check logs")
            self.assertIn("error", err_job)

            self.assertFalse(iot_bridge.is_iot_consent_accepted())
            ok, msg = iot_bridge.publish_mqtt("home/test", "ON")
            self.assertFalse(ok)
            self.assertIn("disclaimer", msg.lower())

            iot_bridge.set_iot_consent(True)
            self.assertTrue(iot_bridge.is_iot_consent_accepted())

    def test_discord_allowlist_and_preflight_and_web_pages(self):
        with patch.dict("os.environ", {"DISCORD_ALLOWED_USER_IDS": "12345, 67890"}):
            self.assertTrue(messengers._is_discord_user_allowed("12345"))
            self.assertFalse(messengers._is_discord_user_allowed("99999"))

        report = preflight.run_preflight(config.load_config())
        self.assertIn("checks", report)
        self.assertIn("ready", report)

        self.assertIn("/flow", web_pages.render_flow_html())
        self.assertIn("/tools", web_pages.render_tools_html("Notice"))
        self.assertIn("/setup", web_pages.render_setup_html())

    def test_silero_vad_cpu_onnx(self):
        import numpy as np
        from riko import asr
        self.assertIsNotNone(asr._silero_vad)
        silence = np.zeros(512, dtype=np.float32)
        self.assertFalse(asr.is_speech_silero(silence))

    def test_bge_small_vocal_fillers_circadian_and_beat(self):
        from riko import audio_beat, heartbeat
        self.assertTrue(vector_memory.ensure_bge_small_model(download_if_missing=False))
        v1 = vector_memory.compute_embedding("I love espresso")
        v2 = vector_memory.compute_embedding("coffee fan")
        self.assertGreater(float(v1 @ v2), 0.50)

        filled = po_contract.maybe_add_vocal_filler("That is a pretty long sentence to speak out loud!", emotion="smug", prob=1.0)
        self.assertTrue(any(filled.startswith(p) for p in ("Heh,", "Pfft,", "Honestly,")))

        late = heartbeat.get_circadian_state(hour=2, idle_seconds=300)
        self.assertTrue(late["sleepy"])
        self.assertTrue(late["dozing"])
        day = heartbeat.get_circadian_state(hour=14, idle_seconds=10)
        self.assertFalse(day["sleepy"])
        self.assertGreaterEqual(audio_beat.get_system_audio_peak(), 0.0)
        self.assertIn(heartbeat.choose_spontaneous_behavior("curious", True), ("silence", "screen", "hobby"))
        self.assertIn(heartbeat.choose_spontaneous_behavior("chill", False), ("silence", "hobby"))


if __name__ == "__main__":
    unittest.main()
