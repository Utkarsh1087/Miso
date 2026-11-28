"""Unit tests for Episodic Memory Journal & Temporal Absence Tracker."""
import json
import time
import unittest
from unittest.mock import patch, mock_open

from riko import episodic_memory


class TestEpisodicMemory(unittest.TestCase):
    def test_add_and_retrieve_episode(self):
        fake_episodes = []
        with patch.object(episodic_memory, "_load_episodes", return_value=fake_episodes), \
             patch.object(episodic_memory, "_save_episodes", side_effect=lambda eps: fake_episodes.extend(eps)):
            episodic_memory.add_episode("Utkarsh and Miso set up Bluetooth light control.", emotion="playful")
            ctx = episodic_memory.get_recent_episodes_context(limit=2)
            self.assertIn("Shared Narrative Memories", ctx)
            self.assertIn("Bluetooth light control", ctx)

    def test_temporal_absence_under_45_mins(self):
        m = mock_open(read_data=json.dumps({"last_seen": time.time() - 600}))
        with patch("os.path.exists", return_value=True), \
             patch("builtins.open", m), \
             patch("riko.episodic_memory.update_last_seen"):
            ctx = episodic_memory.get_temporal_absence_context()
            self.assertEqual(ctx, "")

    def test_temporal_absence_over_1_hour(self):
        m = mock_open(read_data=json.dumps({"last_seen": time.time() - 7200}))
        with patch("os.path.exists", return_value=True), \
             patch("builtins.open", m), \
             patch("riko.episodic_memory.update_last_seen"):
            ctx = episodic_memory.get_temporal_absence_context()
            self.assertIn("Temporal Context: Utkarsh was away for about 2 hours", ctx)
