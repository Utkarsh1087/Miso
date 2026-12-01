"""System Audio Beat Monitor using Windows Core Audio (pycaw) for real-time head-bobbing.
Zero VRAM, runs on a lightweight daemon thread and pushes beat levels only when audio is active.
"""
from __future__ import annotations

import threading
import time

_started = False


def get_system_audio_peak() -> float:
    """Returns current Windows master audio output peak in [0.0, 1.0]."""
    try:
        from pycaw.pycaw import AudioUtilities, IAudioMeterInformation
        from comtypes import CLSCTX_ALL
        devices = AudioUtilities.GetSpeakers()
        interface = devices.Activate(IAudioMeterInformation._iid_, CLSCTX_ALL, None)
        meter = interface.QueryInterface(IAudioMeterInformation)
        return float(meter.GetPeakValue())
    except Exception:
        return 0.0


def start_beat_monitor():
    """Starts background audio beat monitor pushing WebSocket beat events when music plays."""
    global _started
    if _started:
        return
    _started = True

    def _loop():
        from riko import viewer
        was_playing = False
        while True:
            try:
                # Avoid bobbing to Miso's own voice
                if viewer.is_playing():
                    time.sleep(0.15)
                    continue
                peak = get_system_audio_peak()
                if peak > 0.03:
                    was_playing = True
                    viewer._broadcast_ws({"command": "beat", "level": round(min(1.0, peak), 3)})
                    time.sleep(0.08)
                else:
                    if was_playing:
                        was_playing = False
                        viewer._broadcast_ws({"command": "beat", "level": 0.0})
                    time.sleep(0.35)
            except Exception:
                time.sleep(0.5)

    threading.Thread(target=_loop, daemon=True).start()
