"""Unit tests for home lighting control via Arduino / Bluetooth."""
import unittest
from unittest.mock import MagicMock, patch

from riko import home_lighting


class TestHomeLighting(unittest.TestCase):
    def setUp(self):
        home_lighting.close_connection()
        home_lighting._active_port = None

    def tearDown(self):
        home_lighting.close_connection()
        home_lighting._active_port = None

    def test_find_arduino_port_fallback(self):
        with patch("serial.tools.list_ports.comports", return_value=[]):
            home_lighting._active_port = None
            port = home_lighting.find_arduino_port()
            self.assertEqual(port, "COM8")

    def test_set_light_state_on(self):
        mock_serial = MagicMock()
        mock_instance = MagicMock()
        mock_instance.is_open = True
        mock_instance.readline.return_value = b"OK:ON\r\n"
        mock_serial.Serial.return_value = mock_instance

        with patch("riko.home_lighting.serial", mock_serial):
            res = home_lighting.set_light_state("on")
            self.assertIn("ON", res)
            mock_instance.write.assert_called_with(b'1')
            self.assertEqual(home_lighting.get_light_status(), "Room light is currently ON.")

    def test_set_light_state_off(self):
        mock_serial = MagicMock()
        mock_instance = MagicMock()
        mock_instance.is_open = True
        mock_instance.readline.return_value = b"OK:OFF\r\n"
        mock_serial.Serial.return_value = mock_instance

        with patch("riko.home_lighting.serial", mock_serial):
            res = home_lighting.set_light_state("off")
            self.assertIn("OFF", res)
            mock_instance.write.assert_called_with(b'0')
            self.assertEqual(home_lighting.get_light_status(), "Room light is currently OFF.")
