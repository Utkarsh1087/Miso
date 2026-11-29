"""Unit tests for Focus Guard and Flashcard Quiz Engine."""
import unittest
from riko import focus_guard


class TestFocusGuard(unittest.TestCase):
    def test_start_and_stop_focus_mode(self):
        msg = focus_guard.start_focus_mode(duration_mins=15, topic="cs")
        self.assertTrue(focus_guard.is_focus_active())
        self.assertIn("Focus mode activated", msg)

        card = focus_guard.get_current_card()
        self.assertIsNotNone(card)
        self.assertIn("question", card)

        stop_msg = focus_guard.stop_focus_mode()
        self.assertFalse(focus_guard.is_focus_active())
        self.assertIn("Focus mode ended", stop_msg)

    def test_flashcard_correct_and_incorrect_answer(self):
        focus_guard.start_focus_mode(duration_mins=10, topic="cs")
        card = focus_guard.get_current_card()
        if card:
            expected = card["keywords"][0]
            ok, reply = focus_guard.check_flashcard_answer(expected)
            self.assertTrue(ok)
            self.assertIn("Correct", reply)

            ok_wrong, reply_wrong = focus_guard.check_flashcard_answer("completely wrong answer 12345")
            self.assertFalse(ok_wrong)
            self.assertIn("Incorrect", reply_wrong)
        focus_guard.stop_focus_mode()


if __name__ == "__main__":
    unittest.main()
