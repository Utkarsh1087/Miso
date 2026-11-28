"""Persistent Wake-Up Alarm Clock, Timers & Natural Reminders for Riko:
Allows senpai to set countdown timers, custom reminders, and morning wake-up alarms.
When a reminder or alarm triggers, Riko speaks in character to alert senpai!
"""
import datetime
import json
import re
import threading
import time
from typing import List, Optional

from riko import tags, tts, viewer
from riko.config import ROOT

ALARMS_FILE = ROOT / "alarms.json"

_alarms_lock = threading.Lock()
_active_alarm_ringing = False
_alarm_thread: Optional[threading.Thread] = None


def is_ringing() -> bool:
    return _active_alarm_ringing


def stop_ringing() -> str:
    global _active_alarm_ringing
    if _active_alarm_ringing:
        _active_alarm_ringing = False
        return "Alarm silenced! Finally you acknowledged it, senpai. Don't forget what you had to do!"
    return "No alarm or reminder was ringing."


def load_alarms() -> List[dict]:
    if not ALARMS_FILE.exists():
        return []
    try:
        return json.loads(ALARMS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []


def save_alarms(alarms: List[dict]):
    with _alarms_lock:
        ALARMS_FILE.write_text(json.dumps(alarms, indent=2), encoding="utf-8")


def set_timer_seconds(seconds: int, label: str = "Timer") -> str:
    """Sets a countdown timer for N seconds, optionally with a custom reminder label."""
    epoch_time = time.time() + seconds
    mins = seconds // 60
    secs = seconds % 60
    time_str = f"{mins}m {secs}s" if mins > 0 else f"{secs} seconds"

    target_dt = datetime.datetime.fromtimestamp(epoch_time)
    formatted_clock = target_dt.strftime("%I:%M %p").lstrip("0")

    clean_label = label.strip() if label else "Timer"
    is_generic = clean_label.lower() in ["timer", "countdown"]

    alarms = load_alarms()
    alarms.append({
        "timestamp": epoch_time,
        "label": clean_label,
        "formatted": time_str,
        "due_time": formatted_clock,
        "type": "timer" if is_generic else "reminder"
    })
    save_alarms(alarms)

    if is_generic:
        return f"Timer set for {time_str}! I'll remind you when time is up, senpai!"
    return f"Got it, senpai! Reminder set for '{clean_label}' in {time_str} ({formatted_clock})! I won't let you forget~"


def set_alarm_time(
    target_time_str: str,
    label: str = "Wake up",
    day_offset: int = 0,
    specific_date: Optional[datetime.date] = None
) -> str:
    """Sets an alarm or reminder for a specific HH:MM time, optionally with a day offset or date."""
    now = datetime.datetime.now()
    m = re.search(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", target_time_str.lower())
    if not m:
        return "Could not parse the alarm time, senpai."

    hour = int(m.group(1))
    minute = int(m.group(2)) if m.group(2) else 0
    meridiem = m.group(3)

    if meridiem == "pm" and hour < 12:
        hour += 12
    elif meridiem == "am" and hour == 12:
        hour = 0
    elif not meridiem and hour < 8 and hour != 0 and now.hour >= 12:
        # Ambiguous hour like 'at 5' in the afternoon implies 5 PM
        hour += 12

    if specific_date:
        base_date = specific_date
    else:
        base_date = now.date() + datetime.timedelta(days=day_offset)

    target = datetime.datetime.combine(base_date, datetime.time(hour=hour, minute=minute, second=0))
    if not specific_date and day_offset == 0 and target <= now:
        target += datetime.timedelta(days=1)

    epoch_time = target.timestamp()
    clean_label = label.strip() if label else "Wake up"
    is_wakeup = clean_label.lower() in ["wake up", "wake-up", "alarm"]

    days_diff = (target.date() - now.date()).days
    time_fmt = target.strftime("%I:%M %p").lstrip("0")
    if days_diff == 0:
        day_str = "today"
    elif days_diff == 1:
        day_str = "tomorrow"
    else:
        day_str = target.strftime("on %A (%b %d)")

    alarms = load_alarms()
    alarms.append({
        "timestamp": epoch_time,
        "label": clean_label,
        "formatted": f"{day_str} at {time_fmt}".strip(),
        "type": "alarm" if is_wakeup else "reminder"
    })
    save_alarms(alarms)

    if is_wakeup:
        return f"Alarm set for {day_str} at {time_fmt}! Sleep well, senpai~ I will make sure you wake up!"
    return f"Got it, senpai! Reminder set for '{clean_label}' {day_str} at {time_fmt}! I'll be sure to tell you!"


def list_active_alarms() -> str:
    """Lists all active alarms, timers, and reminders."""
    now = time.time()
    alarms = [a for a in load_alarms() if a.get("timestamp", 0) > now]
    if not alarms:
        return "You don't have any active timers, alarms, or reminders right now, senpai!"
    lines = ["Here are your active reminders, senpai:"]
    for a in sorted(alarms, key=lambda x: x["timestamp"]):
        label = a.get("label", "Timer")
        fmt = a.get("formatted", "soon")
        lines.append(f"• {label} — {fmt}")
    return "\n".join(lines)


def clear_all_alarms() -> str:
    """Clears all pending timers and reminders."""
    alarms = load_alarms()
    count = len(alarms)
    save_alarms([])
    if count == 0:
        return "There were no reminders or alarms to clear, senpai."
    return f"Cleared all {count} active timer(s) and reminder(s), senpai!"


def start(cfg: dict):
    global _alarm_thread
    if _alarm_thread and _alarm_thread.is_alive():
        return
    _alarm_thread = threading.Thread(target=_alarm_loop, args=(cfg,), daemon=True)
    _alarm_thread.start()


def _alarm_loop(cfg: dict):
    global _active_alarm_ringing
    while True:
        try:
            now = time.time()
            alarms = load_alarms()
            triggered = []
            remaining = []

            for a in alarms:
                if a["timestamp"] <= now:
                    triggered.append(a)
                else:
                    remaining.append(a)

            if triggered:
                save_alarms(remaining)
                for trig in triggered:
                    label = trig.get("label", "Wake up")
                    atype = trig.get("type", "reminder")
                    print(f"[alarms] ALARM/REMINDER TRIGGERED: {label} ({atype})!")
                    _ring_relentlessly(label, cfg, alarm_type=atype)

            time.sleep(1.0)
        except Exception as e:
            time.sleep(3)


def _ring_relentlessly(label: str, cfg: dict, alarm_type: str = "reminder"):
    global _active_alarm_ringing
    _active_alarm_ringing = True

    is_wakeup = label.lower() in ["wake up", "wake-up", "alarm"] or alarm_type == "alarm"
    is_timer = label.lower() in ["timer", "countdown"] or alarm_type == "timer"

    if is_wakeup:
        roasts = [
            "[angry] Wake up, wake up, wake up, senpai! Your alarm is ringing! Stop drooling on your pillow!",
            "[angry] Senpai! Are you still asleep?! Get out of bed right now before I delete your browser history!",
            "[surprised] Still not moving?! Rise and shine, senpai! You're going to be late for everything today!",
            "[angry] If you don't wake up in three seconds, I'm going to scream into your microphone, senpai!",
        ]
        default_emotion = "angry"
    elif is_timer:
        roasts = [
            "[happy] Ding ding! Your timer is up, senpai! Go check on whatever you were timing!",
            "[surprised] Time's up, senpai! Stop getting distracted and check your timer!",
            "[relaxed] Hey senpai, your timer finished. Don't leave it hanging!",
        ]
        default_emotion = "happy"
    else:
        # Custom topic reminder
        roasts = [
            f"[surprised] Senpai! Ding ding! Here is your reminder to '{label}'! Go do it right now, baka!",
            f"[caring] Hey senpai! Don't forget your reminder: '{label}'! You told me to remind you, so don't ignore it!",
            f"[happy] Time's up for '{label}', senpai! Check it off your list before you forget!",
            f"[angry] Senpai! Did you hear me?! You need to '{label}' right now!",
        ]
        default_emotion = "surprised"

    idx = 0
    while _active_alarm_ringing:
        try:
            raw_text = roasts[idx % len(roasts)]
            idx += 1
            parsed = tags.parse_reply_tags(raw_text, default_emotion=default_emotion)
            wav = tts.speak(parsed.clean_text, cfg, filename="alarm_ring.wav")
            viewer.play(wav, emotion=parsed.emotion, intensity=parsed.intensity, gesture=parsed.gesture, text=parsed.clean_text)
            for _ in range(35):
                if not _active_alarm_ringing:
                    break
                time.sleep(0.2)
        except Exception as e:
            print(f"[alarm error] {e}")
            break
