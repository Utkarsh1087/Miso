"""Unit tests for Slide Deck Presenter and Briefing Engine."""
import unittest
from riko import deck_presenter


class TestDeckPresenter(unittest.TestCase):
    def test_set_and_advance_deck(self):
        slides = [
            {"title": "Slide 1", "bullets": ["First point", "Second point"]},
            {"title": "Slide 2", "bullets": ["Third point"]}
        ]
        msg = deck_presenter.set_deck("Project Review", slides)
        self.assertIn("Project Review", msg)

        deck = deck_presenter.get_deck()
        self.assertEqual(deck["title"], "Project Review")
        self.assertEqual(len(deck["slides"]), 2)
        self.assertEqual(deck["current_index"], 0)

        # Advance
        adv_msg = deck_presenter.advance_slide(1)
        self.assertIn("Slide 2", adv_msg)
        self.assertEqual(deck_presenter.get_deck()["current_index"], 1)

        # Step back
        back_msg = deck_presenter.advance_slide(-1)
        self.assertIn("Slide 1", back_msg)
        self.assertEqual(deck_presenter.get_deck()["current_index"], 0)

    def test_render_deck_html(self):
        html = deck_presenter.render_deck_html()
        self.assertIn("<!DOCTYPE html>", html)
        self.assertIn("deck-container", html)


if __name__ == "__main__":
    unittest.main()
