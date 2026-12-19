"""Organic Context & Mood-Aware Heartbeat for Project Riko.
Riko proactively observes senpai's activity, tracks internal moods,
and chooses organic, human-like responses (including comfortable silence).
"""
import datetime
import random
import threading
import time

from riko import llm, tags, tts, viewer

_last_interaction = time.time()
_is_running = False
_is_busy = False
_lock = threading.RLock()

# Organic mood pool that drifts naturally over time
MOOD_PROFILES = {
    "playful": "Playful and cheeky: you're feeling energetic, teasing senpai with a smirk.",
    "chill": "Mellow and relaxed: content to hang out quietly, peaceful and fond.",
    "curious": "Curious and observant: wondering what senpai is focusing on or building.",
    "caring": "Subtly caring tsundere: making sure senpai isn't overworking or starving, but denying you care.",
    "sleepy": "Sleepy / yawning: it's late or cozy, eyes feeling heavy.",
}
_current_mood = "chill"

MISO_HOBBIES = [
    "sketching a tiny cyberpunk room prop in Blender",
    "grinding chess endgame puzzles while you code",
    "listening to lo-fi anime OSTs and rating them",
    "reading a mystery light novel and judging the main character",
    "organizing my virtual wardrobe and complaining about your messy desktop",
]


def get_circadian_state(hour: int | None = None, idle_seconds: float = 0.0) -> dict:
    """Returns Miso's circadian energy & sleep state based on real time of day."""
    h = datetime.datetime.now().hour if hour is None else int(hour)
    if 23 <= h or h < 5:
        dozing = idle_seconds > 180
        return {"phase": "late_night", "energy": 0.35 if not dozing else 0.15, "sleepy": True, "dozing": dozing}
    if 5 <= h < 11:
        return {"phase": "morning", "energy": 0.75, "sleepy": False, "dozing": False}
    if 11 <= h < 18:
        return {"phase": "afternoon", "energy": 1.0, "sleepy": False, "dozing": False}
    return {"phase": "evening", "energy": 0.80, "sleepy": False, "dozing": False}


def mark_interaction():
    """Resets the idle timer whenever senpai speaks or interacts."""
    global _last_interaction
    with _lock:
        _last_interaction = time.time()


def set_busy(is_busy: bool):
    """Flags that Riko or Senpai is actively engaged in a conversation turn."""
    global _is_busy
    with _lock:
        _is_busy = is_busy
        if is_busy:
            _last_interaction = time.time()


def is_busy() -> bool:
    with _lock:
        return _is_busy


def choose_spontaneous_behavior(mood: str, proactive_vision: bool = True) -> str:
    """Organically chooses 'silence', 'screen', or 'hobby' using mood + randomized weights (no fixed %)."""
    silence_w = random.uniform(0.15, 0.55)
    screen_w = random.uniform(0.15, 0.65) if proactive_vision else 0.0
    hobby_w = random.uniform(0.15, 0.50)

    if mood in ("curious", "playful"):
        screen_w *= random.uniform(1.1, 1.6)
        hobby_w *= random.uniform(1.0, 1.4)
    elif mood in ("sleepy", "chill"):
        silence_w *= random.uniform(1.2, 1.7)

    return random.choices(["silence", "screen", "hobby"], weights=[silence_w, screen_w, hobby_w], k=1)[0]


def start(cfg):
    """Starts the background proactive check-in thread."""
    global _is_running
    if _is_running:
        return
    _is_running = True

    base_interval = cfg.get("proactive_interval", 300)

    def loop():
        global _current_mood
        next_interval = max(35, base_interval * random.uniform(0.55, 1.65))
        while True:
            time.sleep(10)
            now = time.time()
            with _lock:
                idle_time = now - _last_interaction

            # Push circadian state to 3D VRM avatar
            try:
                circ = get_circadian_state(idle_seconds=idle_time)
                viewer._broadcast_ws({"command": "circadian", **circ})
            except Exception:
                pass

            if idle_time >= next_interval:
                hour = datetime.datetime.now().hour
                next_interval = max(35, base_interval * random.uniform(0.55, 1.65))

                # Don't speak while Riko or senpai is in an active turn, or audio is playing
                if is_busy() or viewer.is_playing():
                    mark_interaction()
                    continue

                # Drift mood naturally based on time of day and personality
                if hour >= 23 or hour < 6:
                    _current_mood = "sleepy" if random.random() < 0.65 else "caring"
                else:
                    possible_moods = ["chill", "playful", "curious", "caring"]
                    _current_mood = random.choice(possible_moods)

                mark_interaction()

                behavior = choose_spontaneous_behavior(_current_mood, bool(cfg.get("proactive_vision", True)))

                if behavior == "silence":
                    # Peaceful silence: no spoken audio interruption
                    print(f"[heartbeat] Senpai working quietly. Miso staying in comfortable silence (mood: {_current_mood}).")
                    continue

                from riko import tools

                try:
                    screen_b64 = tools.capture_screen_base64() if behavior == "screen" else None

                    mood_desc = MOOD_PROFILES.get(_current_mood, "Casual and natural.")

                    if screen_b64:
                        prompt = (
                            f"[System Event: Senpai has been working quietly. Your current mood is '{_current_mood}' ({mood_desc}). "
                            "Look at senpai's active screen right now and make 1 short, witty, or observant casual remark "
                            "about what they are working on, reading, or doing. Keep it natural, casual, and under 20 words.]"
                        )
                        raw_answer = llm.reply(prompt, cfg, image_b64=screen_b64)
                    else:
                        hobby = random.choice(MISO_HOBBIES)
                        prompt = (
                            f"[System Event: Senpai has been working quietly at his desk. Your current mood is '{_current_mood}' ({mood_desc}). "
                            f"Your current personal hobby/activity is: {hobby}. "
                            "Make 1 short, spontaneous roommate remark, hobby update, or gentle nudge to senpai in character. "
                            "Keep it natural, playful or relaxed, and under 18 words.]"
                        )
                        raw_answer = llm.reply(prompt, cfg)

                    parsed = tags.parse_reply_tags(raw_answer, default_emotion="relaxed")
                    print(f"[{parsed.emotion.upper()}:{parsed.intensity}] Miso (spontaneous {_current_mood}): {parsed.clean_text}")
                    wav = tts.speak(parsed.clean_text, cfg)
                    viewer.play(wav, emotion=parsed.emotion, intensity=parsed.intensity, gesture=parsed.gesture, text=parsed.clean_text)
                except Exception as e:
                    print(f"[heartbeat note] {e}")

    threading.Thread(target=loop, daemon=True).start()
