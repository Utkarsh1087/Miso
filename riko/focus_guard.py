"""Focus session guardian and flashcard unlock gate for Miso."""
import json
import random
import time
from typing import Tuple
from riko.config import ROOT

_FLASHCARDS_PATH = ROOT / "flashcards.json"

_focus_end_time = 0.0
_focus_topic = "general"
_current_card = None
_correct_streak = 0


def load_flashcards() -> list[dict]:
    if not _FLASHCARDS_PATH.exists():
        return []
    try:
        data = json.loads(_FLASHCARDS_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def is_focus_active() -> bool:
    return time.time() < _focus_end_time


def start_focus_mode(duration_mins: int = 25, topic: str = "general") -> str:
    global _focus_end_time, _focus_topic, _current_card, _correct_streak
    _focus_end_time = time.time() + (max(1, duration_mins) * 60)
    _focus_topic = topic.strip().lower()
    _correct_streak = 0
    _current_card = pick_card(_focus_topic)

    from riko import memory, viewer
    viewer.trigger_action("sit")
    memory.add_episode(
        f"Started {duration_mins}-minute Focus Study Session on '{topic}'.",
        emotion="smug",
        tags=["focus", "study", "productivity"]
    )

    q_text = f"\n\nHere's your first study question:\n\"{_current_card['question']}\"" if _current_card else ""
    return (
        f"Focus mode activated for {duration_mins} minutes on '{topic}'! "
        f"No slacking off or playing games while I'm watching!{q_text}"
    )


def pick_card(topic: str = "general") -> dict | None:
    cards = load_flashcards()
    if not cards:
        return None
    matched = [c for c in cards if c.get("topic") == topic] or cards
    return random.choice(matched)


def get_current_card() -> dict | None:
    return _current_card


def check_flashcard_answer(user_answer: str) -> Tuple[bool, str]:
    global _current_card, _correct_streak
    if not _current_card:
        return True, "No active flashcard question right now, senpai!"

    norm_user = user_answer.strip().lower()
    keywords = [k.lower() for k in _current_card.get("keywords", [])]
    expected = _current_card.get("answer", "")

    is_correct = any(k in norm_user for k in keywords) or (norm_user == expected.lower())
    if is_correct:
        _correct_streak += 1
        old_card = _current_card
        _current_card = pick_card(_focus_topic)
        from riko import memory
        memory.update_affection(1)
        next_q = f" Next question:\n\"{_current_card['question']}\"" if _current_card else ""
        return True, f"Correct! Nice job, senpai! (Current streak: {_correct_streak}){next_q}"
    else:
        return False, f"Incorrect! The correct answer was '{expected}'. Don't get lazy, senpai!"


def stop_focus_mode() -> str:
    global _focus_end_time, _current_card, _correct_streak
    was_active = is_focus_active()
    _focus_end_time = 0.0
    _current_card = None
    streak = _correct_streak
    _correct_streak = 0

    if was_active:
        from riko import memory
        memory.add_episode(
            f"Completed Focus Study Session (Flashcards answered correctly: {streak}).",
            emotion="happy",
            tags=["focus", "study", "complete"]
        )
        return f"Focus mode ended! You completed {_correct_streak if streak == 0 else streak} flashcards correctly! Take a breather, senpai~"
    return "Focus mode wasn't currently running, senpai!"
