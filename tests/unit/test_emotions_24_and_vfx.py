"""Tests for Animama-inspired 24 emotions x 4 intensities, rich pose clips, and three.quarks VFX."""
from pathlib import Path

from riko import emotions_24, tags

ROOT = Path(__file__).resolve().parents[2]


def test_24_emotions_and_4_intensities():
    assert len(emotions_24.TRACKED_EMOTIONS_24) == 24
    assert len(emotions_24.EMOTION_GROUPS_24) == 8

    parsed = tags.parse_reply_tags("[admiration:4][big_arm_heart] That's amazing!")
    assert parsed.rich_emotion == "admiration"
    assert parsed.rich_intensity == 4
    assert parsed.pose_clip == "big-arm-heart"
    assert parsed.emotion == "caring"
    assert parsed.intensity == 3
    assert parsed.clean_text == "That's amazing!"

    parsed2 = tags.parse_reply_tags("[grief:4][apology_bow] I messed up.")
    assert parsed2.rich_emotion == "grief"
    assert parsed2.rich_intensity == 4
    assert parsed2.pose_clip == "apology-bow"
    assert parsed2.emotion == "sad"
    assert parsed2.intensity == 3


def test_rich_pose_clips_and_vfx_assets_present():
    assert len(emotions_24.RICH_POSE_CLIPS) >= 25
    assert (ROOT / "client" / "js" / "quarksVfx.js").is_file()
    assert (ROOT / "client" / "js" / "poseClipPlayer.js").is_file()
    assert (ROOT / "client" / "js" / "richEmotions.js").is_file()
    assert (ROOT / "client" / "js" / "vendor" / "three.quarks.esm.js").is_file()


def test_parse_tagged_segments_multi_reaction_sequence():
    raw = (
        "[NEUTRAL:1] *shrugs\n"
        "[annoyed:1][cross_arms] *crosses arms\n"
        "[annoyed:2][facepalm] *facepalm\n"
        "[confused:1][head_tilt] *tilts head\n"
        "[happy:1][wave] *waves"
    )
    segs = tags.parse_tagged_segments(raw)
    assert len(segs) == 5
    assert segs[0].gesture == "shrug"
    assert segs[1].emotion == "annoyed" and segs[1].gesture == "cross_arms"
    assert segs[2].intensity == 2 and segs[2].gesture == "facepalm"
    assert segs[3].rich_emotion == "confusion" and segs[3].gesture == "head_tilt"
    assert segs[4].emotion == "happy" and segs[4].gesture == "wave"


def test_viewer_motions_page_and_test_motion_endpoint():
    import http.client
    import json
    import threading
    from http.server import HTTPServer
    from riko import viewer

    server = HTTPServer(("127.0.0.1", 0), viewer._Handler)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
        conn.request("GET", "/motions")
        r1 = conn.getresponse()
        body1 = r1.read()
        assert r1.status == 200
        assert b"Miso Motion" in body1

        conn.request(
            "POST",
            "/api/test_motion",
            body=json.dumps({"pose_clip": "apology-bow", "emotion": "joy", "intensity": 4}).encode(),
            headers={"Content-Type": "application/json"},
        )
        r2 = conn.getresponse()
        data2 = json.loads(r2.read().decode())
        assert r2.status == 200
        assert data2["ok"] is True
        assert data2["command"] == "preview"
        assert data2["pose_clip"] == "apology-bow"
        assert data2["rich_emotion"] == "joy"
        assert data2["rich_intensity"] == 4
    finally:
        server.shutdown()
        server.server_close()
