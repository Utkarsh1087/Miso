"""Cycle through Miso's VRMA gestures, pose clips, locomotion, and 24x4 emotions + VFX."""
import json
import time
import urllib.request

URL = "http://127.0.0.1:8080/api/test_motion"

VRMA = ["shrug", "cross_arms", "facepalm", "head_tilt", "point", "wave", "nod", "shake_head", "smug", "sigh", "think"]
BOOTH_VRMA = ["show_full_body", "greeting", "peace_sign", "shoot", "spin", "model_pose", "squat"]
CLIPS = [
    "apology-bow", "big-arm-heart", "blow-a-kiss", "shy-fidget",
    "thinking-chin", "shocked-recoil", "angry-stomp", "laugh-hold", "sleepy-yawn",
    "curious-lean", "proud-hips", "wave-both-hands", "cat-paw", "peace-sign",
    "finger-gun", "dramatic-gasp", "face-cover-blush", "fist-pump", "sad-slump",
    "excited-bounce", "pray-thanks", "sweat-wipe", "peek-shy", "attentive-lean-in",
    "air-quotes", "clap-happy", "salute", "backflip",
]
LOCOMOTION = ["walk", "sit", "dance", "stretch", "spin", "idle"]
EMOTIONS = [
    "admiration", "caring", "love", "respect", "confidence", "gratitude",
    "amusement", "excitement", "joy", "desire", "curiosity", "optimism",
    "fear", "nervousness", "confusion", "anger", "annoyance", "disapproval",
    "disgust", "embarrassment", "remorse", "disappointment", "grief", "sadness",
]


def trigger(payload: dict):
    req = urllib.request.Request(
        URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=5) as resp:
        return json.loads(resp.read().decode("utf-8"))


if __name__ == "__main__":
    sequence = (
        [{"gesture": g} for g in VRMA]
        + [{"vrma_clip": v} for v in BOOTH_VRMA]
        + [{"pose_clip": c} for c in CLIPS]
        + [{"emotion": e, "intensity": 4} for e in EMOTIONS]
        + [{"action": a} for a in LOCOMOTION]
    )
    print(f"Testing {len(sequence)} motions/emotions/VFX on Miso (Ctrl+C to stop)...")
    for idx, item in enumerate(sequence, 1):
        print(f"[{idx}/{len(sequence)}] {item}")
        trigger(item)
        time.sleep(2.4)
    print("Done!")
