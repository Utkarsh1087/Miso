"""Episodic Memory Journal & Temporal Absence Tracker for Miso.

Stores shared narrative experiences in episodes.json, allowing Miso to remember
shared events ("remember when we fixed that Bluetooth LED?") instead of just dry facts.
Also tracks temporal deltas (how long Utkarsh was away) for natural greetings.
"""

import datetime
import json
import os
from pathlib import Path
import time
from typing import List, Dict, Any, Optional

ROOT = Path(__file__).resolve().parent.parent
EPISODES_FILE = str(ROOT / "episodes.json")
STATE_FILE = str(ROOT / ".session_state.json")


def _load_episodes() -> List[Dict[str, Any]]:
    if os.path.exists(EPISODES_FILE):
        try:
            with open(EPISODES_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []
    return []


def _save_episodes(episodes: List[Dict[str, Any]]):
    try:
        with open(EPISODES_FILE, "w", encoding="utf-8") as f:
            json.dump(episodes[-50:], f, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"[episodic] failed to save episodes: {e}")


def add_episode(summary: str, emotion: str = "neutral", tags: Optional[List[str]] = None):
    """Adds a shared experience narrative memory."""
    if not summary or not summary.strip():
        return
    episodes = _load_episodes()
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    episodes.append({
        "timestamp": now_str,
        "summary": summary.strip(),
        "emotion": emotion or "neutral",
        "tags": tags or []
    })
    _save_episodes(episodes)


def get_recent_episodes_context(limit: int = 3) -> str:
    """Returns the most recent narrative shared experiences for LLM context."""
    episodes = _load_episodes()
    if not episodes:
        return ""
    recent = episodes[-limit:]
    lines = [f"- [{e.get('timestamp', 'recent')}]: {e.get('summary', '')}" for e in recent]
    return (
        "\n[Shared Narrative Memories & Past Diary Journal with Utkarsh (Historical past events, NOT immediate activity):\n"
        + "\n".join(lines)
        + "\nThese are past historical moments between you and Utkarsh recorded in your diary. Reference them naturally when talking about past projects.]"
    )


def update_last_seen():
    """Updates the last active timestamp for temporal gap tracking."""
    state = {}
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                state = json.load(f)
        except Exception:
            state = {}
    state["last_seen"] = time.time()
    try:
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2)
    except Exception:
        pass


def get_temporal_absence_context() -> str:
    """Calculates how long Utkarsh was away and returns natural prompt context."""
    if not os.path.exists(STATE_FILE):
        update_last_seen()
        return ""

    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            state = json.load(f)
        last_seen = state.get("last_seen", time.time())
    except Exception:
        update_last_seen()
        return ""

    now = time.time()
    update_last_seen()
    diff_sec = now - last_seen

    # Only report absence if greater than 45 minutes
    if diff_sec < 45 * 60:
        return ""

    hours = diff_sec / 3600.0
    now_dt = datetime.datetime.now()
    current_time_str = now_dt.strftime("%I:%M %p")

    if hours >= 24:
        days = int(hours // 24)
        time_desc = f"about {days} day{'s' if days > 1 else ''}"
    elif hours >= 1.0:
        h = int(hours)
        time_desc = f"about {h} hour{'s' if h > 1 else ''}"
    else:
        mins = int(diff_sec // 60)
        time_desc = f"about {mins} minutes"

    return (
        f"\n[Temporal Context: Utkarsh was away for {time_desc} and just returned. "
        f"It is currently {current_time_str}. Acknowledge his return or what time it is naturally in your tsundere style.]"
    )
