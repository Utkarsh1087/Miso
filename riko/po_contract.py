"""Shared Speech & 69-Emotion Contract (inspired by OpenAmika's po_contract.py).
Maps 69 expressive emotions to Miso's 11 core VRM blendshape emotions,
applies word_replace.json normalization, and parses [pause:ms] markers.
"""
from __future__ import annotations

import json
import re
from typing import Final

from riko.config import ROOT
from riko.tags import SUPPORTED_EMOTION_SET

# 69-emotion vocabulary -> Miso's 11 core VRM emotions
EMOTION_69_MAP: Final[dict[str, str]] = {
    "neutral": "neutral", "calm": "relaxed", "relaxed": "relaxed", "content": "relaxed",
    "peaceful": "relaxed", "serene": "relaxed", "mellow": "relaxed", "chill": "relaxed",
    "happy": "happy", "joyful": "happy", "cheerful": "happy", "delighted": "happy",
    "excited": "happy", "thrilled": "happy", "ecstatic": "happy", "elated": "happy",
    "upbeat": "happy", "gleeful": "happy", "triumphant": "happy", "playful": "happy",
    "amused": "happy", "bright": "happy",
    "caring": "caring", "affectionate": "caring", "warm": "caring", "tender": "caring",
    "fond": "caring", "gentle": "caring", "sympathetic": "caring", "reassuring": "caring",
    "protective": "caring", "devoted": "caring", "empathetic": "caring",
    "flustered": "flustered", "shy": "flustered", "bashful": "flustered", "embarrassed": "flustered",
    "blushing": "flustered", "sheepish": "flustered", "charmed": "flustered", "nervous": "flustered",
    "smug": "smug", "teasing": "smug", "confident": "smug", "mischievous": "smug",
    "sarcastic": "smug", "cocky": "smug", "proud": "smug", "cheeky": "smug",
    "annoyed": "annoyed", "irritated": "annoyed", "grumpy": "annoyed", "impatient": "annoyed",
    "skeptical": "annoyed", "exasperated": "annoyed", "bored": "annoyed", "sulky": "annoyed",
    "stubborn": "annoyed", "reluctant": "annoyed", "unimpressed": "annoyed",
    "angry": "angry", "furious": "angry", "mad": "angry", "indignant": "angry",
    "irate": "angry", "hostile": "angry",
    "jealous": "jealous", "envious": "jealous", "possessive": "jealous", "pouty": "jealous",
    "sad": "sad", "melancholy": "sad", "disappointed": "sad", "gloomy": "sad",
    "wistful": "sad", "nostalgic": "sad", "lonely": "sad", "hurt": "sad",
    "worried": "sad", "uneasy": "sad", "sleepy": "relaxed", "tired": "relaxed",
    "surprised": "surprised", "shocked": "surprised", "startled": "surprised",
    "amazed": "surprised", "curious": "surprised", "confused": "surprised",
}

_PAUSE_RE = re.compile(r"\[pause:\s*(\d+(?:\.\d+)?)\s*(ms|s)?\s*\]", re.IGNORECASE)


def map_rich_emotion(emotion: str) -> str:
    """Maps any of the 69 rich emotions down to Miso's 11 core VRM emotions."""
    key = (emotion or "neutral").strip().lower()
    if key in EMOTION_69_MAP:
        return EMOTION_69_MAP[key]
    if key in SUPPORTED_EMOTION_SET:
        return key
    return "neutral"


def load_word_replacements() -> dict[str, str]:
    p = ROOT / "config" / "word_replace.json"
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8")).get("replacements", {})
    except Exception:
        return {}


def apply_word_replacements(text: str) -> str:
    """Replaces acronyms/slang using config/word_replace.json for cleaner TTS pronunciation."""
    if not text:
        return text
    replacements = load_word_replacements()
    out = text
    for src, dst in replacements.items():
        pattern = re.compile(rf"\b{re.escape(src)}\b")
        out = pattern.sub(dst, out)
    return out


def extract_pause_ms(text: str) -> tuple[str, int]:
    """Strips [pause:400ms] or [pause:0.5s] tags and returns (clean_text, total_pause_ms)."""
    if not text:
        return "", 0
    total_ms = 0
    for m in _PAUSE_RE.finditer(text):
        val = float(m.group(1))
        unit = (m.group(2) or "ms").lower()
        total_ms += int(val * 1000) if unit == "s" else int(val)
    clean = _PAUSE_RE.sub("", text).strip()
    return clean, min(total_ms, 3000)


_FILLERS_BY_EMOTION: Final[dict[str, tuple[str, ...]]] = {
    "flustered": ("W-Wait...", "E-Eh?", "Hmph..."),
    "annoyed": ("Ugh...", "Seriously...", "Tch..."),
    "smug": ("Heh,", "Pfft,", "Honestly,"),
    "surprised": ("Whoa—", "Wait, what?", "Eh?!"),
    "caring": ("Hey,", "Listen,"),
    "sad": ("Sigh...", "Mm..."),
}


def maybe_add_vocal_filler(text: str, emotion: str = "neutral", prob: float = 0.28) -> str:
    """Adds a natural anime vocal filler before speech when one isn't already present."""
    import random
    t = (text or "").strip()
    if len(t) < 20:
        return t
    lower = t.lower()
    if any(lower.startswith(p) for p in ("hmm", "eh", "wait", "ugh", "pfft", "heh", "whoa", "hey", "sigh", "tch", "w-wait", "e-eh")):
        return t
    pool = _FILLERS_BY_EMOTION.get(map_rich_emotion(emotion))
    if not pool or random.random() > prob:
        return t
    return f"{random.choice(pool)} {t}"
