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

    def test_classify_urgency(self):
        self.assertEqual(google_services.classify_urgency("boss@work.com", "URGENT: Server Down", "Please check ASAP"), "🚨 URGENT")
        self.assertEqual(google_services.classify_urgency("noreply@promo.com", "Weekly Newsletter", "Unsubscribe here"), "📰 NEWSLETTER")
        self.assertEqual(google_services.classify_urgency("friend@example.com", "Lunch tomorrow?", "Hey want to meet up?"), "📌 NORMAL")

    @patch("googleapiclient.discovery.build")
    @patch.object(google_services, "get_credentials")
    def test_triage_emails_mock(self, mock_creds, mock_build):
        mock_creds.return_value = MagicMock()
        mock_service = MagicMock()
        mock_build.return_value = mock_service

        mock_service.users().messages().list().execute.return_value = {
            "messages": [{"id": "m1"}]
        }
        mock_service.users().messages().get().execute.return_value = {
            "snippet": "ASAP please check server",
            "payload": {
                "headers": [
                    {"name": "from", "value": "Boss <boss@example.com>"},
                    {"name": "subject", "value": "Emergency breakdown"}
                ]
            }
        }
        res = google_services.triage_emails(max_results=5)
        self.assertIn("Triaged 1 unread email", res)
        self.assertIn("🚨 URGENT", res)
        self.assertIn("Emergency breakdown", res)

    @patch("googleapiclient.discovery.build")
    @patch.object(google_services, "get_credentials")
    def test_create_gmail_draft_mock(self, mock_creds, mock_build):
        mock_obj = MagicMock()
        mock_obj.scopes = ["https://www.googleapis.com/auth/gmail.compose"]
        mock_creds.return_value = mock_obj
        mock_service = MagicMock()
        mock_build.return_value = mock_service
        mock_service.users().drafts().create().execute.return_value = {"id": "d123"}

        res = google_services.create_gmail_draft("test@example.com", "Project Status", "Draft content here")
        self.assertIn("Draft created successfully", res)
        self.assertIn("test@example.com", res)



if __name__ == "__main__":
    unittest.main()
