"""Unified reply tag parsing and deterministic emotion/intensity visual mapping."""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Final

DEFAULT_EMOTION: Final[str] = "neutral"
DEFAULT_INTENSITY: Final[int] = 2

# <= 12 canonical signature gestures (plus idle.vrma as the base resting loop)
SIGNATURE_GESTURES: Final[tuple[str, ...]] = (
    "shrug",
    "cross_arms",
    "facepalm",
    "head_tilt",
    "point",
    "wave",
    "nod",
    "shake_head",
    "smug",
    "sigh",
    "think",
)
SIGNATURE_GESTURE_SET: Final[frozenset[str]] = frozenset(SIGNATURE_GESTURES)

GESTURE_ALIASES: Final[dict[str, str]] = {
    "arms_crossed": "cross_arms",
    "crossed_arms": "cross_arms",
    "palms_up_shrug": "shrug",
    "shrugging": "shrug",
    "face_palm": "facepalm",
    "right_face_palm": "facepalm",
    "tilt": "head_tilt",
    "headtilt": "head_tilt",
    "surprised_head_tilt": "head_tilt",
    "pointing": "point",
    "finger_point": "point",
    "waving": "wave",
    "wave_hello": "wave",
    "nodding": "nod",
    "double_nod": "nod",
    "head_shake": "shake_head",
    "shake": "shake_head",
    "smug_heh": "smug",
    "sighing": "sigh",
    "deflated_sigh": "sigh",
    "thinking": "think",
    "thinking_chin_rest": "think",
}

SUPPORTED_EMOTIONS: Final[tuple[str, ...]] = (
    "neutral",
    "happy",
    "angry",
    "sad",
    "surprised",
    "relaxed",
    "flustered",
    "annoyed",
    "jealous",
    "smug",
    "caring",
)
SUPPORTED_EMOTION_SET: Final[frozenset[str]] = frozenset(SUPPORTED_EMOTIONS)

EMOTION_ALIASES: Final[dict[str, str]] = {
    "joy": "happy",
    "excited": "happy",
    "cheerful": "happy",
    "anger": "angry",
    "mad": "angry",
    "furious": "angry",
    "sadness": "sad",
    "gloom": "sad",
    "disappointed": "sad",
    "shocked": "surprised",
    "alarm": "surprised",
    "calm": "relaxed",
    "content": "relaxed",
    "embarrassed": "flustered",
    "embarrassment": "flustered",
    "shy": "flustered",
    "blush": "flustered",
    "annoyance": "annoyed",
    "irritated": "annoyed",
    "nervous": "annoyed",
    "envy": "jealous",
    "confident": "smug",
    "teasing": "smug",
    "love": "caring",
    "affection": "caring",
    "warm": "caring",
}

# Deterministic (emotion, intensity 1..3) -> VRM expression blendshapes
_BLENDSHAPE_TABLE: Final[dict[str, dict[int, dict[str, float]]]] = {
    "neutral": {
        1: {"neutral": 1.0},
        2: {"neutral": 1.0},
        3: {"neutral": 1.0},
    },
    "happy": {
        1: {"happy": 0.45},
        2: {"happy": 0.75},
        3: {"happy": 1.0},
    },
    "angry": {
        1: {"angry": 0.45},
        2: {"angry": 0.75},
        3: {"angry": 1.0},
    },
    "sad": {
        1: {"sad": 0.35},
        2: {"sad": 0.60},
        3: {"sad": 0.85},
    },
    "surprised": {
        1: {"surprised": 0.40},
        2: {"surprised": 0.70},
        3: {"surprised": 1.0},
    },
    "relaxed": {
        1: {"relaxed": 0.35},
        2: {"relaxed": 0.65},
        3: {"relaxed": 0.95},
    },
    "flustered": {
        1: {"happy": 0.30, "surprised": 0.20},
        2: {"happy": 0.50, "surprised": 0.35},
        3: {"happy": 0.70, "surprised": 0.50},
    },
    "annoyed": {
        1: {"angry": 0.25, "sad": 0.15},
        2: {"angry": 0.45, "sad": 0.25},
        3: {"angry": 0.65, "sad": 0.35},
    },
    "jealous": {
        1: {"angry": 0.35, "sad": 0.20},
        2: {"angry": 0.60, "sad": 0.35},
        3: {"angry": 0.85, "sad": 0.50},
    },
    "smug": {
        1: {"relaxed": 0.40, "happy": 0.20},
        2: {"relaxed": 0.65, "happy": 0.35},
        3: {"relaxed": 0.90, "happy": 0.50},
    },
    "caring": {
        1: {"relaxed": 0.35, "happy": 0.25},
        2: {"relaxed": 0.60, "happy": 0.45},
        3: {"relaxed": 0.85, "happy": 0.65},
    },
}

# Deterministic emotion -> anime VFX id (None when no overlay is desired)
EMOTION_VFX_MAP: Final[dict[str, str | None]] = {
    "neutral": None,
    "relaxed": None,
    "angry": "anger_vein",
    "flustered": "blush_lines",
    "happy": "sparkles",
    "annoyed": "sweatdrop",
    "sad": "gloom_lines",
    "surprised": "shock_marks",
    "caring": "heart_pop",
    "smug": "kira_star",
    "jealous": "annoyed_scribble",
}

# Intensity-3 escalations: swap to a heavier VFX asset at peak emotional intensity
# sad:3   -> gloomy_cloud (animated storm cloud drifts above head — deeper despair)
# flustered:3 -> blush_deep (deep crimson blush from manifest intensityImages)
_VFX_INTENSITY3_OVERRIDE: Final[dict[str, str]] = {
    "sad": "gloomy_cloud",
    "flustered": "blush_band",
}

_VFX_SCALE_BY_INTENSITY: Final[dict[int, float]] = {1: 0.75, 2: 1.0, 3: 1.25}
_VFX_OPACITY_BY_INTENSITY: Final[dict[int, float]] = {1: 0.65, 2: 0.85, 3: 1.0}

_LEADING_TAG_RE = re.compile(r"^\s*\[([^\]]+)\]")
_UNCLOSED_LEADING_TAG_RE = re.compile(r"^\s*\[[^\]]*$")
_EMOTION_TOKEN_RE = re.compile(r"^([a-zA-Z][a-zA-Z0-9_\s-]*?)(?:\s*:\s*([+-]?\d+))?$")
_DELTA_RE = re.compile(r"([+-]?\d+)")


KNOWN_SFX: Final[frozenset[str]] = frozenset(["chime", "pop", "ding", "scold", "boing"])


@dataclass(frozen=True, slots=True)
class ParsedReply:
    emotion: str
    intensity: int
    gesture: str | None
    affection_delta: int
    clean_text: str
    vfx: str | None
    raw_emotion_tag: str = ""
    sfx: str | None = None
    rich_emotion: str = "neutral"
    rich_intensity: int = 2
    pose_clip: str | None = None
    vrma_clip: str | None = None
    custom_pose: dict | None = None


def clamp_intensity(value: object, default: int = DEFAULT_INTENSITY) -> int:
    """Parse intensity and clamp deterministically to 1..3."""
    if isinstance(value, bool) or value is None:
        return max(1, min(3, int(default)))
    if isinstance(value, (int, float)):
        return max(1, min(3, int(value)))
    if isinstance(value, str):
        stripped = value.strip()
        if re.fullmatch(r"[+-]?\d+", stripped):
            return max(1, min(3, int(stripped)))
    return max(1, min(3, int(default)))


def _canonical_token(value: str) -> str:
    return re.sub(r"[\s-]+", "_", value.strip().lower())


def normalize_emotion(value: str | None, default: str = DEFAULT_EMOTION) -> str:
    """Normalize emotion string against SUPPORTED_EMOTIONS, EMOTION_ALIASES, and 69-emotion contract."""
    fallback = default if default in SUPPORTED_EMOTION_SET else DEFAULT_EMOTION
    if not value or not isinstance(value, str):
        return fallback
    key = _canonical_token(value)
    if key in SUPPORTED_EMOTION_SET:
        return key
    if key in EMOTION_ALIASES:
        return EMOTION_ALIASES[key]
    try:
        from riko.po_contract import EMOTION_69_MAP
        if key in EMOTION_69_MAP:
            return EMOTION_69_MAP[key]
    except Exception:
        pass
    try:
        from riko.emotions_24 import TRACKED_EMOTION_24_SET, RICH_EMOTION_ALIASES
        if key in TRACKED_EMOTION_24_SET or key in RICH_EMOTION_ALIASES:
            # Map 24-emotion to closest 11-core emotion
            _map24 = {
                "admiration": "caring", "caring": "caring", "love": "caring",
                "respect": "caring", "confidence": "smug", "gratitude": "happy",
                "amusement": "happy", "excitement": "happy", "joy": "happy",
                "desire": "flustered", "curiosity": "surprised", "optimism": "relaxed",
                "fear": "surprised", "nervousness": "annoyed", "confusion": "surprised",
                "anger": "angry", "annoyance": "annoyed", "disapproval": "jealous",
                "disgust": "annoyed", "embarrassment": "flustered", "remorse": "sad",
                "disappointment": "sad", "grief": "sad", "sadness": "sad",
            }
            r_key = key if key in TRACKED_EMOTION_24_SET else RICH_EMOTION_ALIASES[key]
            return _map24.get(r_key, fallback)
    except Exception:
        pass
    return fallback


def _is_known_emotion_token(value: str) -> bool:
    key = _canonical_token(value)
    if key in SUPPORTED_EMOTION_SET or key in EMOTION_ALIASES:
        return True
    try:
        from riko.emotions_24 import TRACKED_EMOTION_24_SET, RICH_EMOTION_ALIASES
        return key in TRACKED_EMOTION_24_SET or key in RICH_EMOTION_ALIASES
    except Exception:
        return False


def normalize_gesture(value: str | None) -> str | None:
    """Normalize gesture string against SIGNATURE_GESTURES and GESTURE_ALIASES."""
    if not value or not isinstance(value, str):
        return None
    key = _canonical_token(value)
    if key in SIGNATURE_GESTURE_SET:
        return key
    return GESTURE_ALIASES.get(key)


def emotion_to_visual_state(emotion: str, intensity: int = DEFAULT_INTENSITY) -> dict:
    """Return deterministic blendshape weights and anime VFX spec for (emotion, intensity)."""
    emo = normalize_emotion(emotion, default=DEFAULT_EMOTION)
    lvl = clamp_intensity(intensity, default=1 if emo == "neutral" else DEFAULT_INTENSITY)
    blendshapes = dict(_BLENDSHAPE_TABLE[emo][lvl])
    vfx = EMOTION_VFX_MAP[emo]
    # At intensity 3, escalate to heavier VFX asset if one is defined
    if lvl == 3 and emo in _VFX_INTENSITY3_OVERRIDE:
        vfx = _VFX_INTENSITY3_OVERRIDE[emo]
    if vfx is None:
        vfx_scale = 0.0
        vfx_opacity = 0.0
    else:
        vfx_scale = _VFX_SCALE_BY_INTENSITY[lvl]
        vfx_opacity = _VFX_OPACITY_BY_INTENSITY[lvl]
    return {
        "emotion": emo,
        "intensity": lvl,
        "blendshapes": blendshapes,
        "vfx": vfx,
        "vfx_scale": vfx_scale,
        "vfx_opacity": vfx_opacity,
    }


def _parse_motion_spec(raw_spec: str) -> dict | None:
    spec = {}
    for kv in raw_spec.split(","):
        if "=" in kv:
            k, v = kv.split("=", 1)
            k = k.strip()
            try:
                spec[k] = float(v.strip())
            except ValueError:
                pass
    return spec or None


def parse_reply_tags(
    raw_text: str | None,
    *,
    default_emotion: str = DEFAULT_EMOTION,
    default_intensity: int | None = None,
) -> ParsedReply:
    """Parse leading [emotion:intensity][gesture] tags and strip them from spoken/display text."""
    norm_default_emo = normalize_emotion(default_emotion, default=DEFAULT_EMOTION)
    if not raw_text or not isinstance(raw_text, str):
        init_intensity = clamp_intensity(
            default_intensity if default_intensity is not None else (1 if norm_default_emo == "neutral" else DEFAULT_INTENSITY)
        )
        visual = emotion_to_visual_state(norm_default_emo, init_intensity)
        return ParsedReply(
            emotion=visual["emotion"],
            intensity=visual["intensity"],
            gesture=None,
            affection_delta=0,
            clean_text="",
            vfx=visual["vfx"],
            raw_emotion_tag="",
        )

    rest = raw_text
    emotion = norm_default_emo
    intensity: int | None = None
    gesture: str | None = None
    pose_clip: str | None = None
    vrma_clip: str | None = None
    custom_pose: dict | None = None
    rich_emotion: str | None = None
    rich_intensity: int | None = None
    sfx: str | None = None
    affection_delta = 0
    raw_emotion_tag = ""
    saw_emotion = False

    from riko.emotions_24 import clamp_rich_intensity, normalize_rich_emotion, resolve_extra_vrma, resolve_pose_clip

    while True:
        match = _LEADING_TAG_RE.match(rest)
        if not match:
            break
        block = match.group(1).strip()
        rest = rest[match.end():]

        if not block:
            continue

        if block.lower().startswith("motion:"):
            parsed_motion = _parse_motion_spec(block.split(":", 1)[1])
            if parsed_motion and custom_pose is None:
                custom_pose = parsed_motion
            continue

        parts = [p.strip() for p in block.split(",") if p.strip()]
        if not parts:
            continue

        head = parts[0]
        if head.lower().startswith("sfx:"):
            sfx_candidate = head.split(":", 1)[1].strip().lower()
            if sfx_candidate:
                sfx = sfx_candidate
            continue
        has_delta_parts = len(parts) > 1
        emo_match = _EMOTION_TOKEN_RE.match(head)

        if emo_match:
            head_name = emo_match.group(1).strip()
            raw_lvl = emo_match.group(2)
            has_colon = raw_lvl is not None
            is_emo = _is_known_emotion_token(head_name)
            gest_candidate = normalize_gesture(head_name)
            extra_vrma_candidate = resolve_extra_vrma(head_name)
            clip_candidate = resolve_pose_clip(head_name)

            # Treat as gesture when:
            # - it has no `:intensity` and no `, +delta` AND either:
            #   (a) it is a gesture and NOT an emotion (e.g. [cross_arms], [shrug]), OR
            #   (b) we already parsed an emotion tag (handles [relaxed:2][smug]).
            if not has_colon and not has_delta_parts and (gest_candidate is not None or extra_vrma_candidate is not None or clip_candidate is not None) and (not is_emo or saw_emotion):
                if gest_candidate is not None and gesture is None:
                    gesture = gest_candidate
                if extra_vrma_candidate is not None and vrma_clip is None:
                    vrma_clip = extra_vrma_candidate
                if clip_candidate is not None and pose_clip is None:
                    pose_clip = clip_candidate
                continue

            if is_emo and not saw_emotion:
                emotion = normalize_emotion(head_name, default=norm_default_emo)
                intensity = clamp_intensity(raw_lvl, default=DEFAULT_INTENSITY) if has_colon else DEFAULT_INTENSITY
                rich_emotion = normalize_rich_emotion(head_name, default="neutral")
                rich_intensity = clamp_rich_intensity(raw_lvl, default=2) if has_colon else (1 if rich_emotion == "neutral" else 2)
                saw_emotion = True
                raw_emotion_tag = block
                for extra in parts[1:]:
                    dm = _DELTA_RE.search(extra)
                    if dm:
                        affection_delta = int(dm.group(1))
                        break
                continue

            # If a second emotion-like tag appears (unlikely) or unknown tag, ignore cleanly
            if not has_colon:
                if gest_candidate is not None and gesture is None:
                    gesture = gest_candidate
                if extra_vrma_candidate is not None and vrma_clip is None:
                    vrma_clip = extra_vrma_candidate
                if clip_candidate is not None and pose_clip is None:
                    pose_clip = clip_candidate
                if gest_candidate is not None or extra_vrma_candidate is not None or clip_candidate is not None:
                    continue
        else:
            gest_candidate = normalize_gesture(head)
            extra_vrma_candidate = resolve_extra_vrma(head)
            clip_candidate = resolve_pose_clip(head)
            if gest_candidate is not None and gesture is None:
                gesture = gest_candidate
            if extra_vrma_candidate is not None and vrma_clip is None:
                vrma_clip = extra_vrma_candidate
            if clip_candidate is not None and pose_clip is None:
                pose_clip = clip_candidate

    # Handle truncated unclosed leading bracket like "[angry:2"
    if _UNCLOSED_LEADING_TAG_RE.match(rest):
        rest = ""

    clean_text = rest.lstrip()
    sfx_match = re.search(r"\[sfx:\s*([a-zA-Z0-9_-]+)\]", clean_text, re.IGNORECASE)
    if sfx_match:
        if sfx is None:
            sfx = sfx_match.group(1).lower()
        clean_text = re.sub(r"\[sfx:\s*[a-zA-Z0-9_-]+\]\s*", "", clean_text, flags=re.IGNORECASE).strip()

    motion_match = re.search(r"\[motion:\s*([^\]]+)\]", clean_text, re.IGNORECASE)
    if motion_match:
        parsed_motion = _parse_motion_spec(motion_match.group(1))
        if parsed_motion and custom_pose is None:
            custom_pose = parsed_motion
        clean_text = re.sub(r"\[motion:\s*[^\]]+\]\s*", "", clean_text, flags=re.IGNORECASE).strip()

    if not saw_emotion:
        if default_intensity is not None:
            resolved_intensity = clamp_intensity(default_intensity)
        else:
            resolved_intensity = 1 if emotion == "neutral" else DEFAULT_INTENSITY
    else:
        resolved_intensity = intensity if intensity is not None else DEFAULT_INTENSITY

    if gesture is None and pose_clip is None and vrma_clip is None and clean_text:
        inferred_g, inferred_c = _infer_stage_action(clean_text)
        if inferred_g is not None:
            gesture = inferred_g
        if inferred_c is not None:
            pose_clip = inferred_c

    visual = emotion_to_visual_state(emotion, resolved_intensity)
    final_rich_emotion = rich_emotion if rich_emotion is not None else normalize_rich_emotion(visual["emotion"], default="neutral")
    final_rich_intensity = rich_intensity if rich_intensity is not None else (1 if final_rich_emotion == "neutral" else min(4, visual["intensity"]))
    return ParsedReply(
        emotion=visual["emotion"],
        intensity=visual["intensity"],
        gesture=gesture,
        affection_delta=affection_delta,
        clean_text=clean_text,
        vfx=visual["vfx"],
        raw_emotion_tag=raw_emotion_tag,
        sfx=sfx,
        rich_emotion=final_rich_emotion,
        rich_intensity=final_rich_intensity,
        pose_clip=pose_clip,
        vrma_clip=vrma_clip,
        custom_pose=custom_pose,
    )


def strip_reply_tags(raw_text: str | None) -> str:
    """Strip leading [emotion:intensity][gesture] tags from raw LLM text."""
    return parse_reply_tags(raw_text).clean_text


_STAGE_ACTION_HINTS: Final[tuple[tuple[str, str | None, str | None], ...]] = (
    ("backflip", None, "backflip"),
    ("back flip", None, "backflip"),
    ("somersault", None, "backflip"),
    ("crosses arms", "cross_arms", None),
    ("cross arms", "cross_arms", None),
    ("shrug", "shrug", None),
    ("facepalm", "facepalm", None),
    ("tilts head", "head_tilt", None),
    ("tilt head", "head_tilt", None),
    ("points", "point", None),
    ("waves", "wave", None),
    ("nods", "nod", None),
    ("shakes head", "shake_head", None),
    ("smug", "smug", None),
    ("sighs", "sigh", None),
    ("thinks", "think", None),
    ("bow", None, "apology-bow"),
    ("heart", None, "big-arm-heart"),
    ("kiss", None, "blow-a-kiss"),
    ("clap", None, "clap-happy"),
)


def _infer_stage_action(clean_text: str) -> tuple[str | None, str | None]:
    """Infer gesture or pose_clip from *stage directions* (and explicit action words like backflip)."""
    if not clean_text:
        return None, None
    stage_spans = re.findall(r"\*([^*\n]+)(?:\*|$)", clean_text)
    stage_low = " ".join(stage_spans).lower()
    full_low = clean_text.lower()
    for needle, g_val, c_val in _STAGE_ACTION_HINTS:
        if needle in stage_low or (c_val == "backflip" and needle in full_low):
            return g_val, c_val
    return None, None


def parse_tagged_segments(
    raw_text: str | None,
    *,
    default_emotion: str = DEFAULT_EMOTION,
    default_intensity: int | None = None,
) -> list[ParsedReply]:
    """Parse multi-line or inline-tagged LLM replies into per-segment ParsedReply items.

    Allows sequences like:
      [annoyed:1][cross_arms] *crosses arms
      [happy:2][wave] *waves
    to play each emotion, gesture, pose_clip, and 3D VFX in order.
    """
    if not raw_text or not isinstance(raw_text, str):
        return [parse_reply_tags(raw_text, default_emotion=default_emotion, default_intensity=default_intensity)]

    # Split on newlines first, then split mid-line where a new [tag] begins after text
    raw_lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
    chunks: list[str] = []
    for ln in raw_lines:
        # Split before `[word...]` if preceded by non-whitespace non-`]` text
        parts = re.split(r"(?<=[^\s\]])\s+(?=\[[a-zA-Z])", ln)
        for p in parts:
            p = p.strip()
            if p:
                chunks.append(p)

    if not chunks:
        return [parse_reply_tags(raw_text, default_emotion=default_emotion, default_intensity=default_intensity)]

    results: list[ParsedReply] = []
    cur_emo = default_emotion
    cur_int = default_intensity
    for chunk in chunks:
        parsed = parse_reply_tags(chunk, default_emotion=cur_emo, default_intensity=cur_int)
        # Fallback: infer gesture/pose_clip from *stage direction* if no explicit tag was given
        ges = parsed.gesture
        pclip = parsed.pose_clip
        if ges is None and pclip is None and parsed.clean_text:
            ges, pclip = _infer_stage_action(parsed.clean_text)
        if ges != parsed.gesture or pclip != parsed.pose_clip:
            parsed = ParsedReply(
                emotion=parsed.emotion,
                intensity=parsed.intensity,
                gesture=ges,
                affection_delta=parsed.affection_delta,
                clean_text=parsed.clean_text,
                vfx=parsed.vfx,
                raw_emotion_tag=parsed.raw_emotion_tag,
                sfx=parsed.sfx,
                rich_emotion=parsed.rich_emotion,
                rich_intensity=parsed.rich_intensity,
                pose_clip=pclip,
                vrma_clip=parsed.vrma_clip,
            )
        if parsed.clean_text or parsed.gesture or parsed.pose_clip or parsed.vrma_clip:
            results.append(parsed)
        cur_emo = parsed.emotion
        cur_int = parsed.intensity

    return results or [parse_reply_tags(raw_text, default_emotion=default_emotion, default_intensity=default_intensity)]
