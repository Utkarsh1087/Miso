"""Her body: web server for the 3D avatar page with streaming audio, barge-in, and avatar swapping."""
import json
import queue
import sys
import threading
import time
import uuid
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import sounddevice as sd
import soundfile as sf
from urllib.parse import parse_qs, urlparse

from riko import tags, tts
from riko.config import ROOT

HOST, PORT = "127.0.0.1", 8080
WS_PORT = 8081

_clips = queue.Queue()          # voice clips waiting for the page
_finished = threading.Event()   # set when the page says a clip ended
_page_last_seen = float("-inf") # when the page last polled
_avatar = None                  # active .vrm file
_active_avatar_name = "sample_avatar.vrm"
_is_speaking = False            # True while Riko is outputting speech audio
_streaming_active = False       # True while a multi-chunk stream is still synthesizing/pushing
_last_barge_in_partial = ""     # Last spoken fragment captured during barge-in
_ws_clients: set = set()
_ws_loop = None
_SESSION_ID = uuid.uuid4().hex[:12]
_last_pet_reaction_ts = 0.0


def consume_barge_in_partial() -> str:
    """Returns and clears the last spoken partial captured during user barge-in."""
    global _last_barge_in_partial
    val = _last_barge_in_partial
    _last_barge_in_partial = ""
    return val


def _broadcast_ws(payload: dict):
    """Pushes atomic {audio, emotion, gesture, ...} payload to all WebSocket clients."""
    if _ws_loop is None or not _ws_clients:
        return
    msg = json.dumps(payload)

    async def _send_all():
        dead = []
        for ws in list(_ws_clients):
            try:
                await ws.send(msg)
            except Exception:
                dead.append(ws)
        for ws in dead:
            _ws_clients.discard(ws)

    try:
        import asyncio
        asyncio.run_coroutine_threadsafe(_send_all(), _ws_loop)
    except Exception:
        pass


def _push_clip(payload: dict):
    """Queues clip for HTTP /next fallback AND pushes atomically over WebSocket."""
    if payload.get("audio"):
        payload.setdefault("session_id", _SESSION_ID)
    _clips.put(payload)
    _broadcast_ws(payload)


def is_playing() -> bool:
    """Returns True if Riko is currently outputting speech through speakers."""
    return _is_speaking


class _Handler(SimpleHTTPRequestHandler):
    extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        ".js": "application/javascript",
        ".mjs": "application/javascript",
        ".vrm": "application/octet-stream",
        ".vrma": "application/octet-stream",
    }

    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(200)
        self.end_headers()

    def do_GET(self):
        global _page_last_seen, _avatar
        if self.path == "/avatar.vrm":
            if _avatar and _avatar.exists():
                return self._send(_avatar.read_bytes(), "application/octet-stream")
        if self.path == "/avatars":
            avatars_dir = ROOT / "character_files" / "avatars"
            avatars_dir.mkdir(parents=True, exist_ok=True)
            vrms = [f.name for f in avatars_dir.glob("*.vrm")]
            if (ROOT / "character_files" / "sample_avatar.vrm").exists() and "sample_avatar.vrm" not in vrms:
                vrms.insert(0, "sample_avatar.vrm")
            return self._send(json.dumps({"avatars": vrms, "current": _active_avatar_name}).encode(), "application/json")
        if self.path.startswith("/avatar_model/"):
            name = self.path[len("/avatar_model/"):]
            p = ROOT / "character_files" / "avatars" / name
            if not p.exists():
                p = ROOT / "character_files" / name
            if p.exists():
                return self._send(p.read_bytes(), "application/octet-stream")
        if self.path.startswith("/api/memories"):
            from riko import memory
            parsed_url = urlparse(self.path)
            qs = parse_qs(parsed_url.query)
            q = qs.get("q", [""])[0]
            tag = qs.get("tag", [""])[0]
            if q or tag:
                episodes = memory.search_episodes(query=q, tag=tag)
            else:
                raw_eps = memory.load_episodes()
                episodes = [{**ep, "index": i} for i, ep in enumerate(raw_eps)]
            profile = memory.load_profile()
            return self._send(json.dumps({
                "episodes": episodes,
                "facts": profile.get("facts", []),
                "affection": memory.get_affection(),
                "affection_status": memory.get_affection_status()
            }).encode(), "application/json")
        if self.path == "/api/gaze":
            from riko import face_id
            return self._send(json.dumps(face_id.get_gaze_state()).encode(), "application/json")
        if self.path == "/deck":
            from riko import deck_presenter
            return self._send(deck_presenter.render_deck_html().encode("utf-8"), "text/html; charset=utf-8")
        if self.path == "/api/deck_status":
            from riko import deck_presenter
            return self._send(json.dumps(deck_presenter.get_deck()).encode(), "application/json")
        if self.path == "/api/light_status":
            from riko import home_lighting
            return self._send(json.dumps({"status": home_lighting.get_light_status()}).encode(), "application/json")
        if self.path == "/api/usage":
            from riko import usage_ledger
            return self._send(json.dumps(usage_ledger.get_usage_summary()).encode(), "application/json")
        if self.path == "/api/relationship_stage":
            from riko import memory
            return self._send(json.dumps({
                "current": memory.get_relationship_stage(),
                "stages": memory.RELATIONSHIP_STAGES,
            }).encode(), "application/json")
        if self.path == "/api/tools_status":
            from riko import mcp_client, iot_bridge
            status = mcp_client.list_helper_status()
            status["iot_consent_accepted"] = iot_bridge.is_iot_consent_accepted()
            status["scenes"] = list(iot_bridge.load_scenes().keys())
            return self._send(json.dumps(status).encode(), "application/json")
        if self.path == "/api/preflight":
            from riko import preflight
            return self._send(json.dumps(preflight.run_preflight()).encode(), "application/json")
        if self.path == "/api/active_window":
            from riko import tools
            return self._send(json.dumps(tools.get_active_desktop_windows()).encode(), "application/json")
        if self.path == "/motions":
            p = ROOT / "client" / "motions.html"
            if p.exists():
                return self._send(p.read_bytes(), "text/html; charset=utf-8")
        if self.path == "/flow":
            from riko import web_pages
            return self._send(web_pages.render_flow_html().encode("utf-8"), "text/html; charset=utf-8")
        if self.path == "/tools":
            from riko import web_pages
            disc = ROOT / "docs" / "IOT_DISCLAIMER.md"
            disc_txt = disc.read_text(encoding="utf-8") if disc.exists() else ""
            return self._send(web_pages.render_tools_html(disc_txt).encode("utf-8"), "text/html; charset=utf-8")
        if self.path == "/setup":
            from riko import web_pages
            return self._send(web_pages.render_setup_html().encode("utf-8"), "text/html; charset=utf-8")
        if self.path != "/next":
            return super().do_GET()

        _page_last_seen = time.monotonic()
        try:
            item = _clips.get_nowait()
        except queue.Empty:
            item = {"audio": None, "emotion": "neutral", "intensity": 1, "gesture": None, "vfx": None, "text": ""}
        self._send(json.dumps(item).encode(), "application/json")

    def do_POST(self):
        global _is_speaking, _streaming_active
        if self.path == "/done":
            if not _streaming_active:
                _is_speaking = False
            _finished.set()
            return self._send(b"{}", "application/json")
        elif self.path == "/interrupted":
            global _last_barge_in_partial
            try:
                length = int(self.headers.get("content-length", 0))
                if length > 0:
                    body = json.loads(self.rfile.read(length).decode("utf-8"))
                    _last_barge_in_partial = str(body.get("my_partial", "")).strip()
            except Exception:
                pass
            try:
                from riko import llm
                llm.cancel_active_generation()
            except Exception:
                pass
            _streaming_active = False
            _is_speaking = False
            _finished.set()
            return self._send(b"{}", "application/json")
        elif self.path == "/api/tools_action":
            try:
                length = int(self.headers.get("content-length", 0))
                req_json = json.loads((self.rfile.read(length) if length > 0 else b"{}").decode("utf-8"))
                action = req_json.get("action", "")
                from riko import mcp_client, iot_bridge
                if action == "accept_iot":
                    ok = iot_bridge.set_iot_consent(bool(req_json.get("accepted", True)))
                    return self._send(json.dumps({"iot_consent_accepted": ok}).encode(), "application/json")
                elif action == "activate_scene":
                    res = iot_bridge.activate_scene(req_json.get("scene", ""))
                    return self._send(json.dumps({"result": res}).encode(), "application/json")
                elif action == "toggle_mcp":
                    cfg_t = mcp_client.load_tools_config()
                    cfg_t["enabled"] = bool(req_json.get("enabled", True))
                    mcp_client.save_tools_config(cfg_t)
                    return self._send(json.dumps({"enabled": cfg_t["enabled"]}).encode(), "application/json")
                elif action == "ask":
                    job = mcp_client.dispatch_helper_ask(
                        req_json.get("server", "hermes"),
                        req_json.get("task", ""),
                        req_json.get("quoted_words", ""),
                    )
                    return self._send(json.dumps(job).encode(), "application/json")
                elif action == "stop_job":
                    ok = mcp_client.stop_helper_job(req_json.get("job", ""))
                    return self._send(json.dumps({"stopped": ok}).encode(), "application/json")
                return self._send(json.dumps({"error": f"Unknown action '{action}'"}).encode(), "application/json")
            except Exception as e:
                return self._send(json.dumps({"error": str(e)}).encode(), "application/json")
        elif self.path == "/api/test_motion":
            try:
                length = int(self.headers.get("content-length", 0))
                req_json = json.loads((self.rfile.read(length) if length > 0 else b"{}").decode("utf-8"))
                from riko.emotions_24 import clamp_rich_intensity, normalize_rich_emotion, resolve_extra_vrma, resolve_pose_clip
                raw_emo = req_json.get("rich_emotion") or req_json.get("emotion") or "neutral"
                raw_int = req_json.get("rich_intensity") or req_json.get("intensity") or 2
                norm_emo = tags.normalize_emotion(raw_emo)
                clamped_int = tags.clamp_intensity(raw_int)
                visual = tags.emotion_to_visual_state(norm_emo, clamped_int)
                payload = {
                    "command": "preview",
                    "action": req_json.get("action"),
                    "emotion": visual["emotion"],
                    "intensity": visual["intensity"],
                    "vfx": visual["vfx"],
                    "gesture": tags.normalize_gesture(req_json.get("gesture")),
                    "vrma_clip": resolve_extra_vrma(req_json.get("vrma_clip")),
                    "pose_clip": resolve_pose_clip(req_json.get("pose_clip")),
                    "rich_emotion": normalize_rich_emotion(raw_emo, default="neutral"),
                    "rich_intensity": clamp_rich_intensity(raw_int),
                }
                _push_clip(payload)
                return self._send(json.dumps({"ok": True, **payload}).encode(), "application/json")
            except Exception as e:
                return self._send(json.dumps({"error": str(e)}).encode(), "application/json")
        elif self.path == "/api/pet_event":
            global _last_pet_reaction_ts
            try:
                length = int(self.headers.get("content-length", 0))
                req_json = json.loads((self.rfile.read(length) if length > 0 else b"{}").decode("utf-8"))
                ev = str(req_json.get("event", "")).strip().lower()
                part = str(req_json.get("part", "body")).strip().lower()
                now_ts = time.monotonic()
                if ev in ("grabbed", "flung", "perched") and (now_ts - _last_pet_reaction_ts) >= 7.0 and not _is_speaking:
                    _last_pet_reaction_ts = now_ts
                    print(f"[viewer] pet_event: {ev} ({part})", flush=True)

                    def _react():
                        try:
                            from riko import config, llm, tags, tts
                            cfg = config.load_config()
                            if ev == "flung":
                                prompt = f"[Desktop Interaction: Utkarsh just grabbed you by the {part} and flung you across his screen! React in 1 short, snappy, indignant anime line with [angry:2] or [flustered:2].]"
                            elif ev == "grabbed":
                                prompt = f"[Desktop Interaction: Utkarsh just picked you up by your {part} on his desktop! React in 1 short, cheeky anime line with [flustered:2] or [annoyed:2].]"
                            else:
                                prompt = "[Desktop Interaction: You just hopped onto the top edge of Utkarsh's active window! Make 1 short playful remark about sitting on his window.]"
                            raw = llm.reply(prompt, cfg, save_to_history=False)
                            parsed = tags.parse_reply_tags(raw or "", default_emotion="flustered")
                            clean = parsed.clean_text
                            if clean:
                                wav = tts.speak(clean, cfg)
                                play(wav, emotion=parsed.emotion, intensity=parsed.intensity, gesture=parsed.gesture, text=clean, rich_emotion=parsed.rich_emotion, rich_intensity=parsed.rich_intensity, pose_clip=parsed.pose_clip, vrma_clip=parsed.vrma_clip)
                        except Exception as ex:
                            print(f"[viewer] pet_event reaction note: {ex}")

                    threading.Thread(target=_react, daemon=True).start()
                return self._send(json.dumps({"ok": True}).encode(), "application/json")
            except Exception as e:
                return self._send(json.dumps({"error": str(e)}).encode(), "application/json")
        elif self.path == "/api/clear_memory":
            from riko import vector_memory
            backup_path = vector_memory.wipe_memory_with_backup()
            return self._send(json.dumps({"status": "ok", "backup": backup_path}).encode(), "application/json")
        elif self.path == "/api/consolidate":
            length = int(self.headers.get("content-length", 0))
            req_json = json.loads((self.rfile.read(length) if length > 0 else b"{}").decode("utf-8"))
            from riko import vector_memory
            res = vector_memory.consolidate_memories(level=req_json.get("level", "10min"))
            return self._send(json.dumps(res).encode(), "application/json")
        elif self.path in ["/api/chat", "/api/ask"]:
            try:
                length = int(self.headers.get("content-length", 0))
                raw_data = self.rfile.read(length) if length > 0 else b"{}"
                req_json = json.loads(raw_data.decode("utf-8"))
                user_msg = req_json.get("text", "")
                if user_msg:
                    from riko import llm, config
                    cfg = config.load_config()
                    raw_reply = llm.reply(user_msg, cfg)
                    parsed = tags.parse_reply_tags(raw_reply)
                    clean_reply = parsed.clean_text if (parsed.clean_text and parsed.clean_text.strip()) else raw_reply
                    return self._send(json.dumps({
                        "reply": clean_reply,
                        "raw": raw_reply,
                        "emotion": parsed.emotion,
                        "intensity": parsed.intensity,
                        "gesture": parsed.gesture,
                        "vfx": parsed.vfx,
                        "sfx": parsed.sfx,
                        "rich_emotion": parsed.rich_emotion,
                        "rich_intensity": parsed.rich_intensity,
                        "pose_clip": parsed.pose_clip,
                        "vrma_clip": parsed.vrma_clip,
                    }).encode(), "application/json")
            except Exception as e:
                import traceback
                traceback.print_exc()
                return self._send(json.dumps({"error": str(e)}).encode(), "application/json")
        elif self.path == "/api/memories":
            try:
                length = int(self.headers.get("content-length", 0))
                raw_data = self.rfile.read(length) if length > 0 else b"{}"
                req_json = json.loads(raw_data.decode("utf-8"))
                action = req_json.get("action", "")
                from riko import memory
                if action == "add":
                    ep = memory.add_episode(
                        summary=req_json.get("summary", ""),
                        emotion=req_json.get("emotion", "neutral"),
                        tags=req_json.get("tags", [])
                    )
                    return self._send(json.dumps({"status": "ok", "episode": ep}).encode(), "application/json")
                elif action == "update":
                    idx = int(req_json.get("index", -1))
                    ok = memory.update_episode(idx, req_json.get("data", {}))
                    return self._send(json.dumps({"status": "ok" if ok else "error"}).encode(), "application/json")
                elif action == "delete":
                    idx = int(req_json.get("index", -1))
                    ok = memory.delete_episode(idx)
                    return self._send(json.dumps({"status": "ok" if ok else "error"}).encode(), "application/json")
                elif action == "add_fact":
                    fact = req_json.get("fact", "")
                    ok = memory.add_fact(fact)
                    return self._send(json.dumps({"status": "ok" if ok else "error"}).encode(), "application/json")
                return self._send(json.dumps({"error": f"Unknown action '{action}'"}).encode(), "application/json")
            except Exception as e:
                return self._send(json.dumps({"error": str(e)}).encode(), "application/json")
        self._send(b"{}", "application/json")

    def _send(self, body, content_type):
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def _start_ws_server():
    """Starts the WebSocket push server on WS_PORT (8081) for atomic audio+emotion delivery."""
    global _ws_loop
    try:
        import asyncio
        import websockets
    except ImportError:
        return

    async def _handler(ws):
        global _is_speaking, _streaming_active, _page_last_seen, _last_barge_in_partial
        _ws_clients.add(ws)
        _page_last_seen = time.monotonic()
        try:
            async for raw in ws:
                _page_last_seen = time.monotonic()
                try:
                    msg = json.loads(raw)
                except Exception:
                    continue
                mtype = msg.get("type")
                if mtype == "done":
                    if not _streaming_active:
                        _is_speaking = False
                    _finished.set()
                elif mtype == "barge_in":
                    _last_barge_in_partial = str(msg.get("my_partial", "")).strip()
                    try:
                        from riko import llm
                        llm.cancel_active_generation()
                    except Exception:
                        pass
                    _streaming_active = False
                    _is_speaking = False
                    _finished.set()
                elif mtype == "ping":
                    await ws.send(json.dumps({"type": "pong"}))
        finally:
            _ws_clients.discard(ws)

    async def _serve():
        global _ws_loop
        _ws_loop = asyncio.get_running_loop()
        try:
            async with websockets.serve(_handler, HOST, WS_PORT):
                await asyncio.Future()
        except OSError:
            pass

    threading.Thread(target=lambda: asyncio.run(_serve()), daemon=True).start()


def start(cfg):
    global _avatar, _active_avatar_name
    _avatar = ROOT / cfg["vrm_model"]
    _active_avatar_name = _avatar.name
    if not _avatar.exists():
        sys.exit(f"[setup] Avatar not found: {_avatar}. Check vrm_model in character_config.yaml.")
    try:
        server = ThreadingHTTPServer((HOST, PORT), partial(_Handler, directory=str(ROOT / "client")))
    except OSError:
        sys.exit(f"[setup] Port {PORT} is busy (is Riko already running?). Close it or change PORT in riko/viewer.py.")
    threading.Thread(target=server.serve_forever, daemon=True).start()
    _start_ws_server()


def stop_speech():
    """Barge-In: Instantly stops current speech playback on the avatar."""
    global _is_speaking, _streaming_active
    _streaming_active = False
    _is_speaking = False
    while not _clips.empty():
        try:
            _clips.get_nowait()
        except queue.Empty:
            break
    _finished.set()
    _push_clip({"audio": None, "command": "stop"})


def switch_avatar(avatar_name: str) -> bool:
    """Switches the active VRM avatar dynamically."""
    global _avatar, _active_avatar_name
    p = ROOT / "character_files" / "avatars" / avatar_name
    if not p.exists():
        p = ROOT / "character_files" / avatar_name
    if not p.exists():
        return False
    _avatar = p
    _active_avatar_name = avatar_name
    _push_clip({"command": "switch_avatar", "avatar": avatar_name})
    print(f"[viewer] Switched active avatar to: {avatar_name}")
    return True


def trigger_action(action_name: str):
    """Triggers procedural locomotion or expressive movement (walk, dance, sit, stretch, idle, spin)."""
    _push_clip({"command": "action", "action": action_name})
    print(f"[viewer] Triggered avatar action: {action_name}")


def play(
    wav_path,
    emotion="neutral",
    intensity=None,
    gesture=None,
    text="",
    vfx=None,
    rich_emotion=None,
    rich_intensity=None,
    pose_clip=None,
    vrma_clip=None,
    custom_pose=None,
):
    """Play voice on the avatar page or speakers."""
    global _is_speaking
    from riko.emotions_24 import clamp_rich_intensity, normalize_rich_emotion, resolve_extra_vrma, resolve_pose_clip
    norm_emo = tags.normalize_emotion(emotion)
    resolved_intensity = tags.clamp_intensity(
        intensity if intensity is not None else (1 if norm_emo == "neutral" else tags.DEFAULT_INTENSITY)
    )
    visual = tags.emotion_to_visual_state(norm_emo, resolved_intensity)
    resolved_emotion = visual["emotion"]
    resolved_gesture = tags.normalize_gesture(gesture)
    resolved_vrma_clip = resolve_extra_vrma(vrma_clip or gesture)
    resolved_vfx = vfx if vfx is not None else visual["vfx"]
    resolved_rich_emo = normalize_rich_emotion(rich_emotion or emotion, default="neutral")
    resolved_rich_int = clamp_rich_intensity(rich_intensity if rich_intensity is not None else resolved_intensity)
    resolved_pose_clip = resolve_pose_clip(pose_clip or gesture)

    duration = sf.info(wav_path).duration
    _is_speaking = True
    try:
        if time.monotonic() - _page_last_seen < 5:
            _finished.clear()
            _push_clip({
                "audio": f"audio/{wav_path.name}?v={time.time()}",
                "emotion": resolved_emotion,
                "intensity": resolved_intensity,
                "gesture": resolved_gesture,
                "vrma_clip": resolved_vrma_clip,
                "vfx": resolved_vfx,
                "text": text or "",
                "rich_emotion": resolved_rich_emo,
                "rich_intensity": resolved_rich_int,
                "pose_clip": resolved_pose_clip,
                "custom_pose": custom_pose,
            })
            if not _finished.wait(timeout=duration + 1.2):
                pass
        else:
            data, sample_rate = sf.read(wav_path)
            sd.play(data, sample_rate)
            sd.wait()
    finally:
        _is_speaking = False


def play_streaming_sentences(
    sentences,
    cfg=None,
    emotion="neutral",
    intensity=None,
    gesture=None,
    vfx=None,
    rich_emotion=None,
    rich_intensity=None,
    pose_clip=None,
    vrma_clip=None,
):
    """Low-latency streaming: synthesizes and queues sentences as they arrive."""
    global _is_speaking, _streaming_active
    from riko.emotions_24 import clamp_rich_intensity, normalize_rich_emotion, resolve_extra_vrma, resolve_pose_clip
    _streaming_active = True
    _is_speaking = True
    total_dur = 0.0
    audio_end = 0.0
    try:
        _finished.clear()
        idx = 0
        for item in sentences:
            if not _is_speaking:
                # Interrupted / barge-in
                break
            if isinstance(item, dict):
                s_text = item.get("text", "")
                s_emo = item.get("emotion", emotion)
                s_int = item.get("intensity", intensity)
                s_ges = item.get("gesture", gesture)
                s_vfx = item.get("vfx", vfx)
                s_rich_emo = item.get("rich_emotion", rich_emotion)
                s_rich_int = item.get("rich_intensity", rich_intensity)
                s_pose_clip = item.get("pose_clip", pose_clip)
                s_vrma_clip = item.get("vrma_clip", vrma_clip)
            elif hasattr(item, "text"):
                s_text = getattr(item, "text", "")
                s_emo = getattr(item, "emotion", emotion)
                s_int = getattr(item, "intensity", intensity)
                s_ges = getattr(item, "gesture", gesture)
                s_vfx = getattr(item, "vfx", vfx)
                s_rich_emo = getattr(item, "rich_emotion", rich_emotion)
                s_rich_int = getattr(item, "rich_intensity", rich_intensity)
                s_pose_clip = getattr(item, "pose_clip", pose_clip)
                s_vrma_clip = getattr(item, "vrma_clip", vrma_clip)
            else:
                s_text = str(item)
                s_emo = emotion
                s_int = intensity
                s_ges = gesture
                s_vfx = vfx
                s_rich_emo = rich_emotion
                s_rich_int = rich_intensity
                s_pose_clip = pose_clip
                s_vrma_clip = vrma_clip

            if not s_text or not s_text.strip():
                continue

            norm_emo = tags.normalize_emotion(s_emo)
            resolved_intensity = tags.clamp_intensity(
                s_int if s_int is not None else (1 if norm_emo == "neutral" else tags.DEFAULT_INTENSITY)
            )
            visual = tags.emotion_to_visual_state(norm_emo, resolved_intensity)
            resolved_emotion = visual["emotion"]
            resolved_gesture = tags.normalize_gesture(s_ges) if (idx == 0 or s_ges) else None
            resolved_vrma_clip = resolve_extra_vrma(s_vrma_clip or s_ges) if (idx == 0 or s_vrma_clip or s_ges) else None
            resolved_vfx = s_vfx if s_vfx is not None else visual["vfx"]
            resolved_rich_emo = normalize_rich_emotion(s_rich_emo or s_emo, default="neutral")
            resolved_rich_int = clamp_rich_intensity(s_rich_int if s_rich_int is not None else resolved_intensity)
            resolved_pose_clip = resolve_pose_clip(s_pose_clip or s_ges) if (idx == 0 or s_pose_clip or s_ges) else None

            fname = f"stream_{int(time.time() * 1000) % 100000}_{idx}.wav"
            p = tts.speak(s_text, cfg, filename=fname)
            dur = sf.info(p).duration
            total_dur += dur

            if not _is_speaking:
                break

            if time.monotonic() - _page_last_seen < 5:
                _finished.clear()
                audio_end = max(audio_end, time.monotonic()) + dur
                _push_clip({
                    "audio": f"audio/{fname}?v={time.time()}",
                    "emotion": resolved_emotion,
                    "intensity": resolved_intensity,
                    "gesture": resolved_gesture,
                    "vrma_clip": resolved_vrma_clip,
                    "vfx": resolved_vfx,
                    "text": s_text,
                    "rich_emotion": resolved_rich_emo,
                    "rich_intensity": resolved_rich_int,
                    "pose_clip": resolved_pose_clip,
                    "custom_pose": item.get("custom_pose") if isinstance(item, dict) else getattr(item, "custom_pose", None),
                })
            else:
                data, sr = sf.read(p)
                sd.play(data, sr)
                sd.wait()
            idx += 1

        _streaming_active = False
        # Wait until the web client finishes playing all queued sentences
        if time.monotonic() - _page_last_seen < 5 and total_dur > 0 and _is_speaking:
            remaining = max(0.5, audio_end - time.monotonic() + 2.5)
            _finished.wait(timeout=remaining)
    finally:
        _streaming_active = False
        _is_speaking = False


def play_sentences(
    sentences,
    emotion="neutral",
    cfg=None,
    intensity=None,
    gesture=None,
    vfx=None,
    rich_emotion=None,
    rich_intensity=None,
    pose_clip=None,
    vrma_clip=None,
    custom_pose=None,
):
    """Low-latency streaming: synthesizes and queues sentences one after another."""
    global _is_speaking, _streaming_active
    if not sentences:
        return
    from riko.emotions_24 import clamp_rich_intensity, normalize_rich_emotion, resolve_extra_vrma, resolve_pose_clip
    norm_emo = tags.normalize_emotion(emotion)
    resolved_intensity = tags.clamp_intensity(
        intensity if intensity is not None else (1 if norm_emo == "neutral" else tags.DEFAULT_INTENSITY)
    )
    visual = tags.emotion_to_visual_state(norm_emo, resolved_intensity)
    resolved_emotion = visual["emotion"]
    resolved_gesture = tags.normalize_gesture(gesture)
    resolved_vrma_clip = resolve_extra_vrma(vrma_clip or gesture)
    resolved_vfx = vfx if vfx is not None else visual["vfx"]
    resolved_rich_emo = normalize_rich_emotion(rich_emotion or emotion, default="neutral")
    resolved_rich_int = clamp_rich_intensity(rich_intensity if rich_intensity is not None else resolved_intensity)
    resolved_pose_clip = resolve_pose_clip(pose_clip or gesture)

    _streaming_active = True
    _is_speaking = True
    total_dur = 0.0
    audio_end = 0.0
    try:
        from concurrent.futures import ThreadPoolExecutor
        _finished.clear()
        with ThreadPoolExecutor(max_workers=1) as pool:
            # Pre-synthesize next sentence in background while current plays/queues (cuts GPT-SoVITS gap)
            next_future = pool.submit(tts.speak, sentences[0], cfg, f"chunk_{int(time.time() * 1000) % 100000}_0.wav")
            for idx, s in enumerate(sentences):
                if not _is_speaking:
                    break
                try:
                    p = next_future.result()
                    if idx + 1 < len(sentences) and _is_speaking:
                        next_future = pool.submit(
                            tts.speak,
                            sentences[idx + 1],
                            cfg,
                            f"chunk_{int(time.time() * 1000) % 100000}_{idx + 1}.wav",
                        )
                    dur = sf.info(p).duration
                    total_dur += dur
                    if time.monotonic() - _page_last_seen < 5:
                        _finished.clear()
                        audio_end = max(audio_end, time.monotonic()) + dur
                        _push_clip({
                            "audio": f"audio/{p.name}?v={time.time()}",
                            "emotion": resolved_emotion,
                            "intensity": resolved_intensity,
                            "gesture": resolved_gesture if idx == 0 else None,
                            "vrma_clip": resolved_vrma_clip if idx == 0 else None,
                            "vfx": resolved_vfx,
                            "text": s,
                            "rich_emotion": resolved_rich_emo,
                            "rich_intensity": resolved_rich_int,
                            "pose_clip": resolved_pose_clip if idx == 0 else None,
                            "custom_pose": custom_pose if idx == 0 else None,
                        })
                    else:
                        data, sr = sf.read(p)
                        sd.play(data, sr)
                        sd.wait()
                except Exception as e:
                    print(f"[viewer] streaming chunk note: {e}")

        _streaming_active = False
        # Wait until the web client finishes playing all queued sentences
        if time.monotonic() - _page_last_seen < 5 and total_dur > 0 and _is_speaking:
            remaining = max(0.5, audio_end - time.monotonic() + 2.5)
            _finished.wait(timeout=remaining)
    finally:
        _streaming_active = False
        _is_speaking = False
