"""Unit tests for Riko's standalone Google Workspace (Gmail & Calendar) integration."""
import unittest
from unittest.mock import MagicMock, patch
from riko import google_services, tools


class TestGoogleServices(unittest.TestCase):
    def setUp(self):
        self.cfg = {}

    def test_not_available_returns_setup_prompt(self):
        with patch.object(google_services, "is_available", return_value=False):
            res_cal = tools.detect_google_command("check my calendar", self.cfg)
            self.assertIn("credentials.json", res_cal)

            res_email = tools.detect_google_command("check my emails", self.cfg)
            self.assertIn("credentials.json", res_email)

    def test_calendar_upcoming_events_mock(self):
        with patch.object(google_services, "is_available", return_value=True), \
             patch.object(google_services, "get_upcoming_events", return_value="Here is your calendar schedule:\n• Team Standup (10:00 AM)") as mock_cal:
            res = tools.detect_google_command("what's on my calendar today", self.cfg)
            self.assertIn("Team Standup", res)
            mock_cal.assert_called_once()

    def test_gmail_unread_emails_mock(self):
        with patch.object(google_services, "is_available", return_value=True), \
             patch.object(google_services, "get_unread_emails", return_value="You have 1 unread email:\n• From: Professor | Subject: Project Due") as mock_email:
            res = tools.detect_google_command("check my unread emails", self.cfg)
            self.assertIn("Project Due", res)
            mock_email.assert_called_once()

    def test_gmail_search_emails_mock(self):
        with patch.object(google_services, "is_available", return_value=True), \
             patch.object(google_services, "search_emails", return_value="Found 1 email from John") as mock_search:
            res = tools.detect_google_command("search emails from John", self.cfg)
            self.assertIn("Found 1 email", res)
            mock_search.assert_called_once_with("John")


if __name__ == "__main__":
    unittest.main()
