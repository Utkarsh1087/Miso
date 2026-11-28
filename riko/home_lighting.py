"""Home lighting control module for Miso via Bluetooth / Serial (Arduino Uno + HC-05)."""

import os
import time
from typing import Optional

try:
    import serial
    import serial.tools.list_ports as list_ports
except ImportError:
    serial = None
    list_ports = None

# Track last known state and active connection
_last_known_state = "off"
_active_port: Optional[str] = None
_serial_conn: Optional[object] = None


def find_arduino_port() -> Optional[str]:
    """Auto-detects the Bluetooth or USB serial port for Arduino / HC-05."""
    global _active_port
    if _active_port:
        return _active_port

    if list_ports is None:
        return None

    ports = list(list_ports.comports())
    # 1. Prefer known Bluetooth link ports (like COM8 or Standard Serial over Bluetooth)
    for p in ports:
        desc = (p.description or "").lower()
        hwid = (p.hwid or "").lower()
        if "bluetooth" in desc or "bthenum" in hwid:
            if p.device.upper() == "COM8":
                _active_port = p.device
                return _active_port
            if not _active_port:
                _active_port = p.device

    if _active_port:
        return _active_port

    # 2. Check for USB-Serial / CH340 / Arduino ports
    for p in ports:
        desc = (p.description or "").lower()
        if "ch340" in desc or "arduino" in desc or "usb-serial" in desc:
            _active_port = p.device
            return _active_port

    # Default fallback
    return "COM8"


def get_connection():
    """Returns an active, persistent serial connection to the HC-05 / Arduino."""
    global _serial_conn, _active_port
    if serial is None:
        return None

    if _serial_conn is not None:
        try:
            if getattr(_serial_conn, "is_open", False):
                return _serial_conn
        except Exception:
            pass
        try:
            _serial_conn.close()
        except Exception:
            pass
        _serial_conn = None

    port = find_arduino_port() or "COM8"
    try:
        conn = serial.Serial(port, 9600, timeout=1.0)
        time.sleep(0.1)
        _serial_conn = conn
        return _serial_conn
    except Exception as e:
        _active_port = None
        _serial_conn = None
        return None


def close_connection():
    """Closes the persistent serial connection if open."""
    global _serial_conn
    if _serial_conn is not None:
        try:
            _serial_conn.close()
        except Exception:
            pass
        _serial_conn = None


def set_light_state(state: str) -> str:
    """Sends command to turn the light 'on' or 'off'.

    Args:
        state: 'on' or 'off'
    """
    global _last_known_state, _active_port, _serial_conn
    if serial is None:
        return "pyserial is not installed on this system."

    state_norm = str(state).strip().lower()
    cmd_char = b'1' if state_norm in ("on", "true", "1", "high", "enable") else b'0'
    target_state = "ON" if cmd_char == b'1' else "OFF"

    target_port = find_arduino_port() or "COM8"

    conn = get_connection()
    if conn is None:
        # One retry after clearing port cache
        _active_port = None
        conn = get_connection()
        if conn is None:
            return f"Could not connect to Arduino over Bluetooth ({target_port}). Make sure it is powered on."

    try:
        conn.write(cmd_char)
        conn.flush()
        response = ""
        try:
            response = conn.readline().decode("utf-8", errors="ignore").strip()
        except Exception:
            pass

        _last_known_state = target_state.lower()
        if response:
            return f"Room light turned {target_state} (Device response: {response})."
        return f"Room light successfully turned {target_state} via {target_port}."
    except Exception as e:
        close_connection()
        return f"Communication error with Arduino over {target_port}: {e}"


def get_light_status() -> str:
    """Returns the current known status of the room light."""
    return f"Room light is currently {_last_known_state.upper()}."
