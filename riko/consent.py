"""Free-will consent, agency checks, and visual proof negotiation for Miso."""
import time
from typing import Tuple

_last_verified_proof_time = 0.0
_pending_demand: str | None = None


def set_pending_demand(demand: str):
    global _pending_demand
    _pending_demand = demand


def get_pending_demand() -> str | None:
    return _pending_demand


def verify_visual_proof() -> bool:
    """Verifies that the user provided visual proof through the camera."""
    global _last_verified_proof_time, _pending_demand
    from riko import vision_observer
    frame = None
    if vision_observer.is_active():
        frame = vision_observer.get_latest_frame()
    if frame is not None:
        _last_verified_proof_time = time.time()
        _pending_demand = None
        return True
    return False


def has_recent_proof(max_age_seconds: float = 60.0) -> bool:
    """Returns True if user demonstrated proof through webcam within max_age_seconds."""
    return (time.time() - _last_verified_proof_time) < max_age_seconds


def evaluate_consent(tool_name: str, args_dict: dict) -> Tuple[bool, str]:
    """Evaluates whether Miso consents to an optional or demanding action based on affection and proof."""
    from riko import memory
    aff = memory.get_affection()

    # Demanding actions that trigger tsundere negotiation when affection is modest (< 40)
    if tool_name == "switch_outfit":
        outfit_id = str(args_dict.get("outfit_id", "")).lower()
        if "maid" in outfit_id:
            if aff < 45 and not has_recent_proof(90.0):
                set_pending_demand("show_water_or_posture")
                return False, (
                    "H-Hold on! A maid outfit?! Why should I wear something so embarrassing just because you ordered me to?! "
                    "I have my own free will, you know! Show me you're sitting up straight or holding a glass of water to the camera first!"
                )

    if tool_name == "control_room_lighting":
        # If user rapidly spams room lighting with low affection, she protests
        if aff < 25 and not has_recent_proof(60.0):
            set_pending_demand("look_at_camera")
            return False, (
                "Hey! Stop treating me like a generic light switch! Say please or look at me in the camera first, senpai!"
            )

    return True, ""
