"""Local GPT-SoVITS (Video 13 Voice Independence) setup & launch helper.
Helps configure and verify a local GPT-SoVITS API server on RTX 2050 (port 9880).
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import requests

from riko.config import ROOT


def check_sovits_health(url: str = "http://127.0.0.1:9880/tts") -> tuple[bool, str]:
    """Checks if a local GPT-SoVITS server is reachable."""
    try:
        resp = requests.head(url, timeout=2.0)
        return True, f"GPT-SoVITS reachable (HTTP {resp.status_code})"
    except Exception as e:
        return False, f"GPT-SoVITS not running at {url}: {e}"


def main():
    ok, msg = check_sovits_health()
    print(f"[sovits-setup] {msg}")
    if not ok:
        print(
            "\nTo run local GPT-SoVITS on your RTX 2050 (Video 13 Voice Independence):\n"
            "  1. Download GPT-SoVITS v2 Windows bundle (from github.com/RVC-Boss/GPT-SoVITS)\n"
            "  2. Put a clean 5-10s anime voice clip at: character_files/main_sample.wav\n"
            "  3. Start its API server: python api_v2.py -a 127.0.0.1 -p 9880\n"
            "  4. In character_config.yaml, set: tts: sovits\n"
        )
    ref_wav = ROOT / "character_files" / "main_sample.wav"
    print(f"[sovits-setup] Reference clip ({ref_wav.name}): {'FOUND' if ref_wav.exists() else 'MISSING'}")


if __name__ == "__main__":
    main()
