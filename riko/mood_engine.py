"""Mood Inertia & Emotional Momentum Engine for Miso.

Tracks emotional momentum (valence, arousal, frustration, warmth) using
exponential decay toward baseline over real time (~10-15 min half-life).
Zero hardcoded word lists: emotion shifts are driven entirely by the LLM's
own generated tags ([emotion:intensity] and affection deltas).
"""

import math
import time
from typing import Dict, Any

# Baseline tsundere personality parameters
BASELINE_VALENCE = 0.1       # slightly positive baseline
BASELINE_AROUSAL = 0.3       # calm relaxed alert
BASELINE_FRUSTRATION = 0.25  # natural tsundere prickliness
BASELINE_WARMTH = 0.35       # secretly caring

# Half-life of emotional cooling: ~12 minutes (720 seconds)
DECAY_LAMBDA = math.log(2) / 720.0

_current_state: Dict[str, Any] = {
    "valence": BASELINE_VALENCE,
    "arousal": BASELINE_AROUSAL,
    "frustration": BASELINE_FRUSTRATION,
    "warmth": BASELINE_WARMTH,
    "dominant_emotion": "relaxed",
    "intensity": 1,
    "last_update": time.time(),
    "recent_event": ""
}


def _apply_decay():
    """Decays the emotional vector toward baseline based on elapsed real time."""
    now = time.time()
    dt = max(0.0, now - _current_state["last_update"])
    decay_factor = math.exp(-DECAY_LAMBDA * dt)

    _current_state["valence"] = BASELINE_VALENCE + (_current_state["valence"] - BASELINE_VALENCE) * decay_factor
    _current_state["arousal"] = BASELINE_AROUSAL + (_current_state["arousal"] - BASELINE_AROUSAL) * decay_factor
    _current_state["frustration"] = BASELINE_FRUSTRATION + (_current_state["frustration"] - BASELINE_FRUSTRATION) * decay_factor
    _current_state["warmth"] = BASELINE_WARMTH + (_current_state["warmth"] - BASELINE_WARMTH) * decay_factor
    _current_state["last_update"] = now


def update_from_llm_tag(emotion: str, intensity: int = 1, affection_delta: int = 0, event_note: str = ""):
    """Updates mood state vector based on the LLM's own parsed tag and affection."""
    _apply_decay()
    now = time.time()
    em = (emotion or "").lower().strip()
    intensity = max(1, min(3, intensity))

    # Weight of the shift proportional to intensity
    w = 0.25 * intensity

    if em in ("angry", "annoyed"):
        _current_state["frustration"] = min(1.0, _current_state["frustration"] + w * 0.8)
        _current_state["valence"] = max(-1.0, _current_state["valence"] - w * 0.6)
        _current_state["arousal"] = min(1.0, _current_state["arousal"] + w * 0.5)
    elif em in ("flustered", "jealous"):
        _current_state["arousal"] = min(1.0, _current_state["arousal"] + w * 0.8)
        _current_state["warmth"] = min(1.0, _current_state["warmth"] + w * 0.5)
        _current_state["frustration"] = min(1.0, _current_state["frustration"] + w * 0.3)
    elif em in ("happy", "smug"):
        _current_state["valence"] = min(1.0, _current_state["valence"] + w * 0.7)
        _current_state["frustration"] = max(0.0, _current_state["frustration"] - w * 0.5)
        _current_state["arousal"] = min(1.0, _current_state["arousal"] + w * 0.4)
    elif em in ("caring", "relaxed"):
        _current_state["warmth"] = min(1.0, _current_state["warmth"] + w * 0.7)
        _current_state["valence"] = min(1.0, _current_state["valence"] + w * 0.5)
        _current_state["frustration"] = max(0.0, _current_state["frustration"] - w * 0.6)
        _current_state["arousal"] = max(0.1, _current_state["arousal"] - w * 0.3)
    elif em == "sad":
        _current_state["valence"] = max(-1.0, _current_state["valence"] - w * 0.8)
        _current_state["arousal"] = max(0.1, _current_state["arousal"] - w * 0.5)

    if affection_delta != 0:
        _current_state["warmth"] = max(0.0, min(1.0, _current_state["warmth"] + (affection_delta * 0.08)))
        if affection_delta > 0:
            _current_state["frustration"] = max(0.0, _current_state["frustration"] - 0.15)

    _current_state["dominant_emotion"] = em or _current_state["dominant_emotion"]
    _current_state["intensity"] = intensity
    if event_note:
        _current_state["recent_event"] = event_note
    _current_state["last_update"] = now


def get_mood_state() -> Dict[str, Any]:
    """Returns current decayed mood numbers."""
    _apply_decay()
    return dict(_current_state)


def get_mood_prompt() -> str:
    """Generates a rich, non-hardcoded emotional state description for the LLM system prompt."""
    _apply_decay()
    frust = _current_state["frustration"]
    warm = _current_state["warmth"]
    val = _current_state["valence"]
    arouse = _current_state["arousal"]

    descriptors = []
    if frust > 0.6:
        descriptors.append("lingering prickliness/annoyance from earlier interactions (cooling down slowly)")
    elif frust > 0.4:
        descriptors.append("playfully defensive with mild feisty attitude")

    if warm > 0.65:
        descriptors.append("secretly fond, warm, and attentive toward Utkarsh")
    elif warm < 0.2:
        descriptors.append("somewhat guarded and detached")

    if val > 0.5:
        descriptors.append("in high spirits and cheerful")
    elif val < -0.3:
        descriptors.append("feeling slightly down or contemplative")

    if arouse > 0.7:
        descriptors.append("highly animated and expressive")
    elif arouse < 0.2:
        descriptors.append("laid-back, quiet, and chill")

    if not descriptors:
        descriptors.append("balanced tsundere baseline: witty, casual roommate vibe")

    mood_str = "; ".join(descriptors)
    return (
        f"\n[Miso's Persistent Internal State: {mood_str}. "
        f"Let this emotional momentum naturally color your tone and reactions rather than resetting abruptly.]"
    )
