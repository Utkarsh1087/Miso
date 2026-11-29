"""Unit tests for Wardrobe Catalog and Outfit Switching."""
import unittest
from unittest.mock import patch
from riko import wardrobe


class TestWardrobe(unittest.TestCase):
    def test_load_wardrobe_and_list(self):
        outfits = wardrobe.list_outfits()
        self.assertGreater(len(outfits), 0)
        outfit_ids = [o["id"] for o in outfits]
        self.assertIn("school_uniform", outfit_ids)
        self.assertIn("casual_hoodie", outfit_ids)

    @patch("riko.viewer.switch_avatar")
    @patch("riko.viewer.trigger_action")
    @patch("riko.memory.add_episode")
    def test_switch_outfit_success(self, mock_episode, mock_action, mock_avatar):
        res = wardrobe.switch_outfit("casual_hoodie")
        self.assertIn("Cozy Oversized Hoodie", res)
        mock_action.assert_called_with("spin")
        mock_avatar.assert_called_with("sample_avatar.vrm")
        mock_episode.assert_called_once()

    def test_switch_outfit_unknown(self):
        res = wardrobe.switch_outfit("space_suit_999")
        self.assertIn("couldn't find the outfit", res)


if __name__ == "__main__":
    unittest.main()
