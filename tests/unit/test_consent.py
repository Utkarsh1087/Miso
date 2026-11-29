"""Unit tests for Free-Will Consent and Visual Proof Negotiation."""
import unittest
from unittest.mock import patch
from riko import consent


class TestConsentEngine(unittest.TestCase):
    @patch("riko.memory.get_affection", return_value=20)
    def test_demanding_maid_outfit_refused_at_low_affection(self, mock_aff):
        consented, msg = consent.evaluate_consent("switch_outfit", {"outfit_id": "maid_dress"})
        self.assertFalse(consented)
        self.assertIn("maid outfit", msg.lower())

    @patch("riko.memory.get_affection", return_value=85)
    def test_demanding_maid_outfit_consented_at_high_affection(self, mock_aff):
        consented, msg = consent.evaluate_consent("switch_outfit", {"outfit_id": "maid_dress"})
        self.assertTrue(consented)
        self.assertEqual(msg, "")

    @patch("riko.memory.get_affection", return_value=20)
    def test_casual_outfit_consented_normally(self, mock_aff):
        consented, msg = consent.evaluate_consent("switch_outfit", {"outfit_id": "casual_hoodie"})
        self.assertTrue(consented)
        self.assertEqual(msg, "")

    @patch("riko.vision_observer.is_active", return_value=True)
    @patch("riko.vision_observer.get_latest_frame", return_value=object())
    def test_visual_proof_verification(self, mock_frame, mock_active):
        verified = consent.verify_visual_proof()
        self.assertTrue(verified)
        self.assertTrue(consent.has_recent_proof(10.0))


if __name__ == "__main__":
    unittest.main()
