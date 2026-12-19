"""Talk to Riko: press Enter (or hands-free), speak, and she answers out loud on the avatar page.

    your voice -> asr.py -> text -> llm.py -> her reply -> tts.py -> her voice -> viewer.py -> avatar

Run:  uv run main.py                 (uses asr / tts from character_config.yaml)
      uv run main.py --hands-free    (auto-listens when you speak without pressing Enter)
      uv run main.py --tts fish      (override the voice)
      uv run main.py --asr groq      (override the ears)
"""
import argparse
import datetime
import os
import signal
import sys
import threading
import time

from riko import alarms, asr, audio_beat, face_id, heartbeat, hotkeys, llm, memory, messengers, po_contract, preflight, tags, tts, vector_memory, viewer, vision_observer, voice_id
from riko.config import load_config


def main():
    if sys.platform == "win32":
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    parser = argparse.ArgumentParser(description="Talk to Riko.")
    parser.add_argument("--asr", choices=["local", "groq"], help="speech to text (overrides the config)")
    parser.add_argument("--tts", choices=["sovits"], help="her voice (overrides the config)")
    parser.add_argument("--hands-free", action="store_true", help="continuous listening without pressing Enter")
    parser.add_argument("--check", action="store_true", help="run pre-flight checks and exit")
    parser.add_argument("--diagnose", action="store_true", help="bundle diagnostic zip in logs/ and exit")
    parser.add_argument("--wipe-memory", action="store_true", help="backup and wipe memory stores, then exit")
    args = parser.parse_args()

    cfg = load_config()
    if args.check:
        import json
        report = preflight.run_preflight(cfg)
        print(json.dumps(report, indent=2))
        sys.exit(0 if report.get("ready") else 1)
    if args.diagnose:
        zp = preflight.create_diagnose_bundle()
        print(f"[diagnose] Diagnostic bundle created: {zp}")
        return
    if args.wipe_memory:
        bp = vector_memory.wipe_memory_with_backup()
        print(f"[memory] Backed up to {bp} and wiped active memory.")
        return

    preflight.kill_stale_instance("miso")
    preflight.record_instance_pid("miso")

    def _handle_exit_signal(signum, frame):
        try:
            viewer.stop_speech()
        except Exception:
            pass
        raise KeyboardInterrupt

    for _sig in (signal.SIGINT, getattr(signal, "SIGTERM", None)):
        if _sig is not None:
            try:
                signal.signal(_sig, _handle_exit_signal)
            except Exception:
                pass
    cfg["asr"] = args.asr or cfg["asr"]
    cfg["tts"] = args.tts or cfg["tts"]
    if args.hands_free:
        cfg["hands_free"] = True

    mode = "hands-free" if cfg.get("hands_free") else "push-to-talk"
    print(f"\n=== Miso Desktop Companion Active ===")
    print(f"• Model: {cfg.get('groq_model', cfg.get('model', 'openai/gpt-oss-120b'))}  |  Ears: {cfg['asr']} ({mode})  |  Voice: {cfg['tts']}")
    print(f"• Hotkeys: Ctrl+Alt+R (Screen Vision), Ctrl+Alt+C (Camera Vision)")
    print(f"• Control Center: http://127.0.0.1:8080/flow  (/tools, /setup)")
    if os.getenv("TELEGRAM_BOT_TOKEN"):
        print(f"• Telegram: Connected")
    if os.getenv("DISCORD_BOT_TOKEN"):
        print(f"• Discord: Connected")
    llm.check(cfg)
    asr.check(cfg)
    tts.check(cfg)
    viewer.start(cfg)
    heartbeat.start(cfg)
    audio_beat.start_beat_monitor()
    messengers.start_messengers(cfg)

    if cfg.get("tts") == "sovits":
        def _warmup_sovits():
            try:
                tts.speak("Hey.", cfg, filename="warmup.wav")
                print("[tts] GPT-SoVITS warmed up on GPU.", flush=True)
            except Exception:
                pass
        threading.Thread(target=_warmup_sovits, daemon=True).start()
    alarms.start(cfg)
    vision_observer.start(cfg)
    face_id.start_proactive_face_greeting(cfg)
    print(f"• Status: Ready & listening...\n", flush=True)

    # Setup global hotkeys: Ctrl+Alt+R (Screen Vision) and Ctrl+Alt+C (Camera Vision)
    def handle_hotkey_inspect():
        print("\n[hotkey] Ctrl+Alt+R pressed! Inspecting active screen...")
        try:
            raw_answer = llm.reply("Look at my screen and give me your snarky reaction or advice in 1-2 sentences!", cfg, save_to_history=False)
            parsed = tags.parse_reply_tags(raw_answer)
            emotion = parsed.emotion
            clean_answer = parsed.clean_text
            print(f"[{emotion.upper()}:{parsed.intensity}] Miso: {clean_answer}")
            viewer.play(tts.speak(clean_answer, cfg), emotion=emotion, intensity=parsed.intensity, gesture=parsed.gesture, text=clean_answer, rich_emotion=parsed.rich_emotion, rich_intensity=parsed.rich_intensity, pose_clip=parsed.pose_clip, vrma_clip=parsed.vrma_clip)
        except Exception as e:
            print(f"[hotkey error] {e}")

    def handle_hotkey_camera():
        print("\n[hotkey] Ctrl+Alt+C pressed! Looking through webcam camera at senpai...")
        try:
            raw_answer = llm.reply("Look at me through the camera and give me your snarky reaction in 1-2 sentences!", cfg, save_to_history=False)
            parsed = tags.parse_reply_tags(raw_answer)
            emotion = parsed.emotion
            clean_answer = parsed.clean_text
            print(f"[{emotion.upper()}:{parsed.intensity}] Miso: {clean_answer}")
            viewer.play(tts.speak(clean_answer, cfg), emotion=emotion, intensity=parsed.intensity, gesture=parsed.gesture, text=clean_answer, rich_emotion=parsed.rich_emotion, rich_intensity=parsed.rich_intensity, pose_clip=parsed.pose_clip, vrma_clip=parsed.vrma_clip)
        except Exception as e:
            print(f"[hotkey error] {e}")

    hotkeys.setup_global_hotkeys(
        on_inspect_screen=handle_hotkey_inspect,
        on_inspect_camera=handle_hotkey_camera
    )

    # Proactive startup greeting with temporal awareness, mood & robust persona fallback
    def trigger_startup_greeting():
        try:
            temporal_ctx, mood = memory.get_temporal_context()
            prompt = (
                f"[{temporal_ctx} "
                f"Greet Utkarsh in 1 short, lively, authentic sentence matching your mood and time of day! "
                f"Do NOT repeat prior lines. Begin with [emotion:intensity] (1-3) and optional [gesture] e.g. [happy:2] or [relaxed:1].]"
            )
            raw_answer = llm.reply(prompt, cfg, save_to_history=False)
            parsed = tags.parse_reply_tags(raw_answer or "", default_emotion="happy")
            emotion = parsed.emotion
            intensity = parsed.intensity
            gesture = parsed.gesture
            clean_answer = parsed.clean_text

            # Robust fallback guard: if LLM returned empty, too short (<6 chars), or single token ("Done!")
            if not clean_answer or len(clean_answer) < 6 or clean_answer.lower() in ["done!", "done", "ok", "..."]:
                profile = memory.load_profile()
                now_ts = time.time()
                last_seen = profile.get("last_seen_timestamp", now_ts)
                mins_elapsed = max(0, int((now_ts - last_seen) / 60))
                hour = datetime.datetime.now().hour
                aff = memory.get_affection()
                fallback_text, fallback_emotion = memory.get_fallback_greeting(mins_elapsed, hour, aff)
                clean_answer = fallback_text
                emotion = fallback_emotion
                intensity = 2
                gesture = None

            memory.record_greeting(clean_answer)
            memory.update_session_active()

            print(f"\nMiso (startup): [{emotion.upper()}:{intensity}] {clean_answer}\n", flush=True)
            sentences = tts.split_into_sentences(clean_answer)
            if len(sentences) > 1 and (time.monotonic() - viewer._page_last_seen < 5):
                viewer.play_sentences(sentences, emotion=emotion, cfg=cfg, intensity=intensity, gesture=gesture, rich_emotion=parsed.rich_emotion, rich_intensity=parsed.rich_intensity, pose_clip=parsed.pose_clip, vrma_clip=parsed.vrma_clip)
            else:
                wav_path = tts.speak(clean_answer, cfg)
                viewer.play(wav_path, emotion=emotion, intensity=intensity, gesture=gesture, text=clean_answer, rich_emotion=parsed.rich_emotion, rich_intensity=parsed.rich_intensity, pose_clip=parsed.pose_clip, vrma_clip=parsed.vrma_clip)
        except Exception as e:
            pass

    threading.Thread(target=trigger_startup_greeting, daemon=True).start()

    while True:
        try:
            # Passes barge-in hook and flags busy so vision observer never interrupts speech
            barge_in_hook = viewer.stop_speech if cfg.get("barge_in", False) else None

            def on_speech_detected():
                heartbeat.set_busy(True)
                print("\n[ears] 🎙️ Hearing speech...", flush=True)
                if barge_in_hook:
                    barge_in_hook()

            recording = asr.record(cfg, on_speech_start=on_speech_detected)
            if recording is None:
                heartbeat.set_busy(False)
                continue
            
            print("[ears] ⏳ Transcribing audio...", flush=True)
            text = asr.transcribe(recording, cfg)
            if not text:
                print("[ears] 💨 (Filtered background noise)", flush=True)
                heartbeat.set_busy(False)
                continue
            
            print(f"\nYou: {text}", flush=True)

            # Skip wake-word filtering — rely on VAD threshold instead

            # Verify speaker voice identity if enrolled
            speaker_tag = ""
            if voice_id.has_enrolled_voice():
                is_senpai, confidence, status = voice_id.verify_speaker(recording)
                if is_senpai:
                    speaker_tag = "[Speaker: Utkarsh Senpai] "
                elif status == "stranger_detected":
                    lower_t = text.lower()
                    if not any(w in lower_t for w in ("miso", "riko", "riku")):
                        print(f"[ears] 🔇 Ignored non-Utkarsh voice ({confidence:.2f}): {text[:60]}", flush=True)
                        heartbeat.set_busy(False)
                        continue
                    speaker_tag = "[Speaker: Unfamiliar Stranger (Voice does NOT match Senpai)] "

            barge_in_partial = viewer.consume_barge_in_partial()
            raw_answer = llm.reply(speaker_tag + text, cfg, audio_bytes=recording, my_partial=barge_in_partial)

            # Extract emotion, intensity, optional gesture, and affection delta like [happy:2, +2][wave]
            parsed = tags.parse_reply_tags(raw_answer)
            emotion = parsed.emotion
            intensity = parsed.intensity
            gesture = parsed.gesture
            if parsed.affection_delta:
                memory.apply_affection_delta(parsed.raw_emotion_tag or f"{emotion}, {parsed.affection_delta:+d}")
            clean_answer = parsed.clean_text

            if not clean_answer or len(clean_answer) < 4:
                fb_text, fb_emo = memory.get_conversational_fallback(text)
                clean_answer = fb_text
                emotion = fb_emo
                intensity = 2
                gesture = None

            segments = tags.parse_tagged_segments(raw_answer)
            if len(segments) > 1 and (time.monotonic() - viewer._page_last_seen < 5):
                stream_items = []
                for seg in segments:
                    seg_text, seg_pause = po_contract.extract_pause_ms(seg.clean_text)
                    seg_spoken = po_contract.apply_word_replacements(seg_text)
                    if not seg_spoken:
                        seg_spoken = " "
                    stream_items.append({
                        "text": seg_spoken,
                        "emotion": seg.emotion,
                        "intensity": seg.intensity,
                        "gesture": seg.gesture,
                        "vfx": seg.vfx,
                        "rich_emotion": seg.rich_emotion,
                        "rich_intensity": seg.rich_intensity,
                        "pose_clip": seg.pose_clip,
                        "vrma_clip": seg.vrma_clip,
                        "custom_pose": seg.custom_pose,
                    })
                print(f"Miso: [{emotion.upper()}:{intensity}] ({len(stream_items)} reactions)\n", flush=True)
                memory.update_session_active()
                viewer.play_streaming_sentences(stream_items, cfg=cfg)
                pause_ms = 0
            else:
                clean_answer, pause_ms = po_contract.extract_pause_ms(clean_answer)
                spoken_answer = po_contract.apply_word_replacements(clean_answer)

                print(f"Miso: [{emotion.upper()}:{intensity}] {clean_answer}\n", flush=True)
                memory.update_session_active()

                sentences = tts.split_into_sentences(spoken_answer)
                if len(sentences) > 1 and (time.monotonic() - viewer._page_last_seen < 5):
                    viewer.play_sentences(sentences, emotion=emotion, cfg=cfg, intensity=intensity, gesture=gesture, rich_emotion=parsed.rich_emotion, rich_intensity=parsed.rich_intensity, pose_clip=parsed.pose_clip, vrma_clip=parsed.vrma_clip, custom_pose=parsed.custom_pose)
                else:
                    wav_path = tts.speak(spoken_answer, cfg)
                    viewer.play(wav_path, emotion=emotion, intensity=intensity, gesture=gesture, text=clean_answer, rich_emotion=parsed.rich_emotion, rich_intensity=parsed.rich_intensity, pose_clip=parsed.pose_clip, vrma_clip=parsed.vrma_clip, custom_pose=parsed.custom_pose)
            if pause_ms > 0:
                time.sleep(pause_ms / 1000.0)
            time.sleep(0.35)  # Acoustic room decay
            heartbeat.mark_interaction()
            heartbeat.set_busy(False)
        except (KeyboardInterrupt, EOFError):
            print("\nBye!")
            return
        except Exception as e:  # one bad turn should not end the chat
            print(f"[error] {type(e).__name__}: {e}")


if __name__ == "__main__":
    main()
