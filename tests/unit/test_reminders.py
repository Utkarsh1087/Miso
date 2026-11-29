"""Unit tests for Riko's Natural Reminder Engine and Alarms."""
import unittest
from unittest.mock import patch
from riko import alarms, tools


class TestRemindersEngine(unittest.TestCase):
    def setUp(self):
        self.cfg = {}

    @patch.object(alarms, "save_alarms")
    @patch.object(alarms, "load_alarms", return_value=[])
    def test_relative_reminder_with_topic(self, mock_load, mock_save):
        res = tools.detect_alarm_command("remind me in 10 minutes to drink water", self.cfg)
        self.assertIn("drink water", res)
        self.assertIn("10m 0s", res)

    @patch.object(alarms, "save_alarms")
    @patch.object(alarms, "load_alarms", return_value=[])
    def test_reverse_relative_reminder(self, mock_load, mock_save):
        res = tools.detect_alarm_command("remind me to check the oven in 15 minutes", self.cfg)
        self.assertIn("check the oven", res)
        self.assertIn("15m 0s", res)

    @patch.object(alarms, "save_alarms")
    @patch.object(alarms, "load_alarms", return_value=[])
    def test_tomorrow_reminder(self, mock_load, mock_save):
        res = tools.detect_alarm_command("remind me tomorrow at 4 pm to call mom", self.cfg)
        self.assertIn("call mom", res)
        self.assertIn("tomorrow at 4:00 PM", res)

    @patch.object(alarms, "save_alarms")
    @patch.object(alarms, "load_alarms", return_value=[])
    def test_weekday_reminder(self, mock_load, mock_save):
        res = tools.detect_alarm_command("remind me on monday at 9 am to submit report", self.cfg)
        self.assertIn("submit report", res)
        self.assertTrue("on Monday" in res or "tomorrow" in res)

    @patch.object(alarms, "save_alarms")
    @patch.object(alarms, "load_alarms", return_value=[])
    def test_wake_up_alarm(self, mock_load, mock_save):
        res = tools.detect_alarm_command("wake me up at 8 am", self.cfg)
        self.assertIn("Alarm set for", res)
        self.assertIn("8:00 AM", res)

    @patch.object(alarms, "load_alarms", return_value=[
        {"timestamp": 9999999999.0, "label": "drink water", "formatted": "in 10 mins"}
    ])
    def test_list_reminders(self, mock_load):
        res = tools.detect_alarm_command("what are my reminders", self.cfg)
        self.assertIn("drink water", res)
        self.assertIn("Here are your active reminders", res)

    @patch.object(alarms, "save_alarms")
    @patch.object(alarms, "load_alarms", return_value=[{"timestamp": 9999999999.0}])
    def test_clear_reminders(self, mock_load, mock_save):
        res = tools.detect_alarm_command("clear all reminders", self.cfg)
        self.assertIn("Cleared all 1 active", res)


if __name__ == "__main__":
    unittest.main()
