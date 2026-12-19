"""Animama-inspired 24 Emotions x 4 Intensities & JSON Pose Clip Registry.

Provides 24 tracked emotions across 8 opposing groups (1..4 intensity scale)
and a registry of rich JSON pose/reaction clips while remaining 100%
compatible with Miso's core 11-emotion / 11-VRMA contract in riko/tags.py.
"""
from __future__ import annotations

import re
from typing import Final

EMOTION_GROUPS_24: Final[tuple[str, ...]] = (
    "affection",
    "esteem",
    "delight",
    "drive",
    "alarm",
    "rejection",
    "revulsion",
    "gloom",
)

EMOTION_GROUP_MEMBERS_24: Final[dict[str, tuple[str, ...]]] = {
    "affection": ("admiration", "caring", "love"),
    "esteem": ("respect", "confidence", "gratitude"),
    "delight": ("amusement", "excitement", "joy"),
    "drive": ("desire", "curiosity", "optimism"),
    "alarm": ("fear", "nervousness", "confusion"),
    "rejection": ("anger", "annoyance", "disapproval"),
    "revulsion": ("disgust", "embarrassment", "remorse"),
    "gloom": ("disappointment", "grief", "sadness"),
}

TRACKED_EMOTIONS_24: Final[tuple[str, ...]] = tuple(
    e for g in EMOTION_GROUPS_24 for e in EMOTION_GROUP_MEMBERS_24[g]
)
TRACKED_EMOTION_24_SET: Final[frozenset[str]] = frozenset(TRACKED_EMOTIONS_24) | frozenset({"neutral"})

# Map Miso's 11 core / 69-emotion aliases into the 24-emotion vocabulary
RICH_EMOTION_ALIASES: Final[dict[str, str]] = {
    "happy": "joy",
    "cheerful": "joy",
    "delighted": "joy",
    "elated": "joy",
    "ecstatic": "excitement",
    "thrilled": "excitement",
    "playful": "amusement",
    "funny": "amusement",
    "angry": "anger",
    "mad": "anger",
    "furious": "anger",
    "irate": "anger",
    "annoyed": "annoyance",
    "irritated": "annoyance",
    "grumpy": "annoyance",
    "skeptical": "disapproval",
    "unimpressed": "disapproval",
    "sad": "sadness",
    "gloomy": "sadness",
    "melancholy": "sadness",
    "lonely": "sadness",
    "heartbroken": "grief",
    "devastated": "grief",
    "surprised": "excitement",
    "shocked": "fear",
    "startled": "fear",
    "confused": "confusion",
    "puzzled": "confusion",
    "curious": "curiosity",
    "interested": "curiosity",
    "relaxed": "optimism",
    "calm": "optimism",
    "content": "optimism",
    "hopeful": "optimism",
    "flustered": "embarrassment",
    "shy": "embarrassment",
    "blush": "embarrassment",
    "blushing": "embarrassment",
    "embarrassed": "embarrassment",
    "bashful": "embarrassment",
    "sheepish": "embarrassment",
    "nervous": "nervousness",
    "anxious": "nervousness",
    "worried": "nervousness",
    "jealous": "disapproval",
    "envious": "disapproval",
    "smug": "confidence",
    "confident": "confidence",
    "proud": "confidence",
    "teasing": "amusement",
    "warm": "caring",
    "affectionate": "love",
    "fond": "caring",
    "tender": "caring",
    "sorry": "remorse",
    "apologetic": "remorse",
    "guilty": "remorse",
    "grateful": "gratitude",
    "thankful": "gratitude",
    "impressed": "admiration",
    "amazed": "admiration",
    "disgusted": "disgust",
    "grossed_out": "disgust",
    "disappointed": "disappointment",
    "let_down": "disappointment",
}

# Rich JSON pose clips (animaPoseClip/2.0 compatible) available in client/animations/clips/
RICH_POSE_CLIPS: Final[tuple[str, ...]] = (
    "apology-bow",
    "big-arm-heart",
    "blow-a-kiss",
    "shy-fidget",
    "thinking-chin",
    "shocked-recoil",
    "angry-stomp",
    "laugh-hold",
    "sleepy-yawn",
    "curious-lean",
    "proud-hips",
    "wave-both-hands",
    "cat-paw",
    "peace-sign",
    "finger-gun",
    "dramatic-gasp",
    "face-cover-blush",
    "fist-pump",
    "sad-slump",
    "excited-bounce",
    "pray-thanks",
    "sweat-wipe",
    "peek-shy",
    "attentive-lean-in",
    "air-quotes",
    "clap-happy",
    "salute",
    "backflip",
)
RICH_POSE_CLIP_SET: Final[frozenset[str]] = frozenset(RICH_POSE_CLIPS)

POSE_CLIP_ALIASES: Final[dict[str, str]] = {
    "bow": "apology-bow",
    "apology": "apology-bow",
    "gomen": "apology-bow",
    "heart": "big-arm-heart",
    "arm_heart": "big-arm-heart",
    "love_heart": "big-arm-heart",
    "kiss": "blow-a-kiss",
    "blow_kiss": "blow-a-kiss",
    "cheer": "excited-bounce",
    "jump_joy": "excited-bounce",
    "fidget": "shy-fidget",
    "shy": "shy-fidget",
    "chin_think": "thinking-chin",
    "recoil": "shocked-recoil",
    "stomp": "angry-stomp",
    "laugh": "laugh-hold",
    "giggle": "laugh-hold",
    "yawn": "sleepy-yawn",
    "sleepy": "sleepy-yawn",
    "lean_in": "attentive-lean-in",
    "curious": "curious-lean",
    "hips": "proud-hips",
    "hands_on_hips": "proud-hips",
    "wave_both": "wave-both-hands",
    "nya": "cat-paw",
    "cat": "cat-paw",
    "peace": "peace-sign",
    "v_sign": "peace-sign",
    "bang": "finger-gun",
    "gasp": "dramatic-gasp",
    "cover_blush": "face-cover-blush",
    "hide_face": "face-cover-blush",
    "pump": "fist-pump",
    "yes": "fist-pump",
    "slump": "sad-slump",
    "bounce": "excited-bounce",
    "excited": "excited-bounce",
    "pray": "pray-thanks",
    "thanks": "pray-thanks",
    "thank_you": "pray-thanks",
    "phew": "sweat-wipe",
    "wipe_sweat": "sweat-wipe",
    "peek": "peek-shy",
    "quotes": "air-quotes",
    "clap": "clap-happy",
    "applause": "clap-happy",
    "flip": "backflip",
    "somersault": "backflip",
}


def clamp_rich_intensity(value: object, default: int = 2) -> int:
    """Clamp intensity to Animama's 1..4 scale."""
    if isinstance(value, bool) or value is None:
        return max(1, min(4, int(default)))
    if isinstance(value, (int, float)):
        return max(1, min(4, int(value)))
    if isinstance(value, str):
        s = value.strip()
        if re.fullmatch(r"[+-]?\d+", s):
            return max(1, min(4, int(s)))
    return max(1, min(4, int(default)))


def normalize_rich_emotion(value: str | None, default: str = "neutral") -> str:
    """Normalize an emotion token to one of the 24 tracked emotions (or neutral)."""
    if not value or not isinstance(value, str):
        return default
    key = re.sub(r"[\s-]+", "_", value.strip().lower()).strip("_")
    if key in TRACKED_EMOTION_24_SET:
        return key
    if key in RICH_EMOTION_ALIASES:
        return RICH_EMOTION_ALIASES[key]
    return default


def resolve_pose_clip(value: str | None) -> str | None:
    """Normalize a gesture/reaction token to a JSON pose clip ID if available."""
    if not value or not isinstance(value, str):
        return None
    slug = re.sub(r"[\s_]+", "-", value.strip().lower()).strip("-")
    if slug in RICH_POSE_CLIP_SET:
        return slug
    snake = slug.replace("-", "_")
    return POSE_CLIP_ALIASES.get(snake)


EXTRA_VRMA_CLIPS: Final[tuple[str, ...]] = (
    "show_full_body",
    "greeting",
    "peace_sign",
    "shoot",
    "spin",
    "model_pose",
    "squat",
)
EXTRA_VRMA_CLIP_SET: Final[frozenset[str]] = frozenset(EXTRA_VRMA_CLIPS)

EXTRA_VRMA_ALIASES: Final[dict[str, str]] = {
    "vrma_01": "show_full_body",
    "vrma_02": "greeting",
    "vrma_03": "peace_sign",
    "vrma_04": "shoot",
    "vrma_05": "spin",
    "vrma_06": "model_pose",
    "vrma_07": "squat",
    "full_body": "show_full_body",
    "greet": "greeting",
    "peace": "peace_sign",
    "twirl": "spin",
    "pose": "model_pose",
}


def resolve_extra_vrma(value: str | None) -> str | None:
    """Normalize an extra VRMA clip token (e.g., BOOTH VRMA_MotionPack) to its filename slug."""
    if not value or not isinstance(value, str):
        return None
    snake = re.sub(r"[\s-]+", "_", value.strip().lower()).strip("_")
    if snake in EXTRA_VRMA_CLIP_SET:
        return snake
    return EXTRA_VRMA_ALIASES.get(snake)
