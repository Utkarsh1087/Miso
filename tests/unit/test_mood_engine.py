"""Unit tests for Mood Inertia & Emotional Momentum Engine."""
import time
import unittest

from riko import mood_engine


class TestMoodEngine(unittest.TestCase):
    def setUp(self):
        mood_engine._current_state["valence"] = mood_engine.BASELINE_VALENCE
        mood_engine._current_state["arousal"] = mood_engine.BASELINE_AROUSAL
        mood_engine._current_state["frustration"] = mood_engine.BASELINE_FRUSTRATION
        mood_engine._current_state["warmth"] = mood_engine.BASELINE_WARMTH
        mood_engine._current_state["last_update"] = time.time()

    def test_annoyance_increases_frustration(self):
        initial_frust = mood_engine._current_state["frustration"]
        mood_engine.update_from_llm_tag("annoyed", intensity=2)
        self.assertGreater(mood_engine._current_state["frustration"], initial_frust)

    def test_caring_increases_warmth_decreases_frustration(self):
        mood_engine._current_state["frustration"] = 0.8
        mood_engine.update_from_llm_tag("caring", intensity=2, affection_delta=2)
        self.assertGreater(mood_engine._current_state["warmth"], mood_engine.BASELINE_WARMTH)
        self.assertLess(mood_engine._current_state["frustration"], 0.8)

    def test_decay_toward_baseline(self):
        mood_engine._current_state["frustration"] = 0.95
        mood_engine._current_state["last_update"] = time.time() - 3600  # 1 hour ago
        state = mood_engine.get_mood_state()
        # After 1 hour (~5 half-lives), frustration should be decayed very close to baseline
        self.assertLess(state["frustration"], 0.4)
        self.assertGreaterEqual(state["frustration"], mood_engine.BASELINE_FRUSTRATION)

    def test_get_mood_prompt_generates_natural_context(self):
        prompt = mood_engine.get_mood_prompt()
        self.assertIn("Miso's Persistent Internal State:", prompt)
        self.assertIn("Let this emotional momentum naturally color your tone", prompt)
