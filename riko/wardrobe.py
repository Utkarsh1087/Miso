"""Wardrobe outfit catalog and dynamic switching for Miso."""
from pathlib import Path
import yaml
from riko.config import ROOT

_WARDROBE_PATH = ROOT / "wardrobe.yaml"


def load_wardrobe() -> dict:
    """Loads wardrobe catalog from wardrobe.yaml."""
    if not _WARDROBE_PATH.exists():
        return {"outfits": {}}
    try:
        data = yaml.safe_load(_WARDROBE_PATH.read_text(encoding="utf-8"))
        return data or {"outfits": {}}
    except Exception as e:
        print(f"[wardrobe error] Failed to load wardrobe.yaml: {e}")
        return {"outfits": {}}


def list_outfits() -> list[dict]:
    """Returns list of available outfits with metadata."""
    data = load_wardrobe()
    outfits = data.get("outfits", {})
    return [{"id": k, **v} for k, v in outfits.items()]


def switch_outfit(outfit_id: str) -> str:
    """Switches Miso's active outfit with a 360° spin reveal and logs milestone."""
    from riko import viewer, memory
    data = load_wardrobe()
    outfits = data.get("outfits", {})

    target_id = outfit_id.strip().lower()
    if target_id not in outfits:
        for k, v in outfits.items():
            if target_id in k or target_id in v.get("name", "").lower():
                target_id = k
                break

    if target_id not in outfits:
        available = ", ".join(f"'{k}' ({v.get('name')})" for k, v in outfits.items())
        return f"I couldn't find the outfit '{outfit_id}'. Available outfits: {available}."

    outfit = outfits[target_id]
    vrm_file = outfit.get("vrm", "sample_avatar.vrm")

    # Trigger 360-degree pirouette spin reveal
    viewer.trigger_action("spin")

    # Switch avatar in viewer
    viewer.switch_avatar(vrm_file)

    # Record milestone episode
    memory.add_episode(
        f"Changed outfit to '{outfit.get('name')}' ({target_id}).",
        emotion="smug",
        tags=["wardrobe", "outfit", "style"]
    )

    return f"T-Turn around! Don't peek while I change... *spins* Alright, I changed into my {outfit.get('name')}! How does it look, senpai?!"
