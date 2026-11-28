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


def start(cfg):
    """Starts the background proactive check-in thread."""
    global _is_running
    if _is_running:
        return
    _is_running = True

    base_interval = cfg.get("proactive_interval", 300)

    def loop():
        global _current_mood
        while True:
            # Check every 10 seconds with natural +/- 25% timing jitter
            jitter = random.uniform(0.75, 1.25)
            active_interval = max(45, base_interval * jitter)

            time.sleep(10)
            now = time.time()
            with _lock:
                idle_time = now - _last_interaction

            if idle_time >= active_interval:
                # Avoid interrupting in the middle of the night (2 AM to 7 AM)
                hour = datetime.datetime.now().hour
                if 2 <= hour < 7:
                    mark_interaction()
                    continue

                # Don't speak while Riko or senpai is in an active turn, or audio is playing
                if is_busy() or viewer.is_playing():
                    mark_interaction()
                    continue

                # Drift mood naturally based on time of day and personality
                if hour >= 23 or hour < 6:
                    _current_mood = "sleepy" if random.random() < 0.7 else "chill"
                else:
                    possible_moods = ["chill", "playful", "curious", "caring"]
                    _current_mood = random.choice(possible_moods)

                mark_interaction()

                # Roll for behavior:
                # 40% Chance: Comfortable Shared Silence (Real companion doesn't nag; enjoys peaceful presence)
                # 35% Chance: Spontaneous Screen Observation (Looks at your code/screen and comments)
                # 25% Chance: Conversational Nudge / Gentle Check-in
                roll = random.random()

                if roll < 0.40:
                    # Peaceful silence: no spoken audio interruption
                    print(f"[heartbeat] Senpai working quietly. Miso staying in comfortable silence (mood: {_current_mood}).")
                    continue

                from riko import tools

                try:
                    # Collect ambient environmental signals
                    ambient_notes = []
                    try:
                        from riko import home_lighting
                        if hour >= 19 and "OFF" in home_lighting.get_light_status():
                            ambient_notes.append("It is evening and his room lighting is currently OFF. You can tease him about coding in the dark or offer to turn it on.")
                    except Exception:
                        pass

                    try:
                        from riko import google_services
                        if google_services.is_available():
                            cal_summary = google_services.get_upcoming_events(days=1)
                            if "No events scheduled" not in cal_summary and "Error" not in cal_summary:
                                ambient_notes.append(f"Upcoming schedule today: {cal_summary[:120]}")
                    except Exception:
                        pass

                    ambient_ctx = ("\n[Ambient Context: " + "; ".join(ambient_notes) + "]") if ambient_notes else ""

                    use_screen_vision = cfg.get("proactive_vision", True) and (roll < 0.75)
                    screen_b64 = tools.capture_screen_base64() if use_screen_vision else None

                    mood_desc = MOOD_PROFILES.get(_current_mood, "Casual and natural.")

                    if screen_b64:
                        prompt = (
                            f"[System Event: Senpai has been working quietly. Your current mood is '{_current_mood}' ({mood_desc}).{ambient_ctx} "
                            "Look at senpai's active screen right now and make 1 short, witty, or observant casual remark "
                            "about what they are working on, reading, or doing. Keep it natural, casual, and under 20 words.]"
                        )
                        raw_answer = llm.reply(prompt, cfg, image_b64=screen_b64)
                    else:
                        prompt = (
                            f"[System Event: Senpai has been working quietly at his desk. Your current mood is '{_current_mood}' ({mood_desc}).{ambient_ctx} "
                            "Make 1 short, spontaneous remark or gentle nudge to senpai in character. "
                            "Keep it natural, playful or relaxed, and under 15 words.]"
                        )
                        raw_answer = llm.reply(prompt, cfg)

                    parsed = tags.parse_reply_tags(raw_answer, default_emotion="relaxed")
                    print(f"[{parsed.emotion.upper()}:{parsed.intensity}] Miso (spontaneous {_current_mood}): {parsed.clean_text}")
                    wav = tts.speak(parsed.clean_text, cfg)
                    viewer.play(wav, emotion=parsed.emotion, intensity=parsed.intensity, gesture=parsed.gesture, text=parsed.clean_text)
                except Exception as e:
                    print(f"[heartbeat note] {e}")

    threading.Thread(target=loop, daemon=True).start()
