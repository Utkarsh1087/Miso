"""MQTT / Home Assistant IoT Bridge & Scenes Engine (inspired by OpenAmika's servers/openamika-iot)."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import requests

from riko.config import ROOT


def _session_state_path() -> Path:
    return ROOT / ".session_state.json"


def _scenes_path() -> Path:
    return ROOT / "config" / "scenes.json"


def is_iot_consent_accepted() -> bool:
    p = _session_state_path()
    if not p.exists():
        return False
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return bool(data.get("iot_consent_accepted", False))
    except Exception:
        return False


def set_iot_consent(accepted: bool) -> bool:
    p = _session_state_path()
    data = {}
    if p.exists():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            data = {}
    data["iot_consent_accepted"] = bool(accepted)
    p.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data["iot_consent_accepted"]


def load_scenes() -> dict[str, Any]:
    p = _scenes_path()
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8")).get("scenes", {})
    except Exception:
        return {}


def publish_mqtt(topic: str, payload: str) -> tuple[bool, str]:
    """Publishes an MQTT message if paho-mqtt is available and broker is configured."""
    if not is_iot_consent_accepted():
        return False, "IoT safety disclaimer has not been accepted yet (visit /tools to accept)."
    host = os.getenv("MQTT_BROKER_HOST", "127.0.0.1")
    port = int(os.getenv("MQTT_BROKER_PORT", "1883"))
    try:
        import paho.mqtt.publish as publish
        publish.single(topic, payload=payload, hostname=host, port=port)
        return True, f"Published to {topic}"
    except ImportError:
        ha_url = os.getenv("HOME_ASSISTANT_URL", "").rstrip("/")
        ha_token = os.getenv("HOME_ASSISTANT_TOKEN", "")
        if ha_url and ha_token:
            try:
                resp = requests.post(
                    f"{ha_url}/api/services/mqtt/publish",
                    headers={"Authorization": f"Bearer {ha_token}"},
                    json={"topic": topic, "payload": payload},
                    timeout=5,
                )
                return resp.ok, f"Home Assistant HTTP {resp.status_code}"
            except Exception as e:
                return False, str(e)
        return False, "paho-mqtt not installed and HOME_ASSISTANT_URL not configured."
    except Exception as e:
        return False, str(e)


def activate_scene(scene_name: str) -> str:
    """Applies a smart-home scene from config/scenes.json (Arduino lamp + optional MQTT)."""
    scenes = load_scenes()
    key = (scene_name or "").strip().lower()
    if key not in scenes:
        avail = ", ".join(scenes.keys()) or "none"
        return f"Unknown scene '{scene_name}'. Available scenes: {avail}."

    scene = scenes[key]
    results = []
    if "arduino_light" in scene:
        try:
            from riko import home_lighting
            results.append(home_lighting.set_light_state(scene["arduino_light"]))
        except Exception as e:
            results.append(f"Arduino error: {e}")

    mqtt_topics = scene.get("mqtt_topics", {})
    if mqtt_topics and is_iot_consent_accepted():
        for topic, payload in mqtt_topics.items():
            ok, msg = publish_mqtt(topic, payload)
            results.append(f"MQTT({topic}): {msg}")

    return f"Activated '{key}' scene! " + " | ".join(results)
