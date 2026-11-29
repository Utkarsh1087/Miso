"""Unit tests for Episodic Task Ledger and Memories CRUD endpoint."""
import json
import unittest
from unittest.mock import patch
from riko import memory


class TestEpisodicMemory(unittest.TestCase):
    def test_add_load_search_update_delete_episodes(self):
        sample = [
            {"timestamp": "2026-11-28 10:00", "summary": "Tested Arduino Uno on COM8", "emotion": "playful", "tags": ["arduino", "hardware"]}
        ]
        with patch.object(memory, "_episodes_path") as mock_path:
            import tempfile
            from pathlib import Path
            with tempfile.TemporaryDirectory() as tmpdir:
                ep_file = Path(tmpdir) / "episodes.json"
                ep_file.write_text(json.dumps(sample), encoding="utf-8")
                mock_path.return_value = ep_file

                # Load
                eps = memory.load_episodes()
                self.assertEqual(len(eps), 1)
                self.assertEqual(eps[0]["tags"], ["arduino", "hardware"])

                # Add
                added = memory.add_episode("Completed 20 pushups", emotion="happy", tags=["workout", "health"])
                self.assertEqual(added["summary"], "Completed 20 pushups")
                self.assertEqual(len(memory.load_episodes()), 2)

                # Search
                results = memory.search_episodes(tag="workout")
                self.assertEqual(len(results), 1)
                self.assertEqual(results[0]["summary"], "Completed 20 pushups")
                self.assertEqual(results[0]["index"], 1)

                # Update
                ok = memory.update_episode(1, {"summary": "Completed 30 pushups", "tags": ["workout", "beast"]})
                self.assertTrue(ok)
                updated_eps = memory.load_episodes()
                self.assertEqual(updated_eps[1]["summary"], "Completed 30 pushups")
                self.assertIn("beast", updated_eps[1]["tags"])

                # Delete
                ok_del = memory.delete_episode(0)
                self.assertTrue(ok_del)
                remaining = memory.load_episodes()
                self.assertEqual(len(remaining), 1)
                self.assertEqual(remaining[0]["summary"], "Completed 30 pushups")


if __name__ == "__main__":
    unittest.main()
