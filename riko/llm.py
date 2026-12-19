"""Her brain: hybrid tool architecture combining instant pre-filtering (0ms) with LLM function calling."""
import json
import os
import re
import sys
import threading
import time

from openai import OpenAI

from riko import memory, tags, tools
from riko.config import ROOT

MAX_HISTORY_TURNS = 24  # keeps the last 24 messages in context across restarts without token spikes
_active_cancel_event = threading.Event()


def cancel_active_generation():
    """Signals any active streaming/in-flight LLM generation to abort."""
    _active_cancel_event.set()


def format_barge_in_prompt(user_text: str, my_partial: str = "") -> str:
    """Anchors a user barge-in interruption to the exact words Miso was speaking."""
    if not my_partial or not my_partial.strip():
        return user_text
    return f'[When I was saying "{my_partial.strip()}", Utkarsh interrupted and said]: {user_text}'


def history_window(all_turns: list[dict], keep: int = MAX_HISTORY_TURNS, step: int = 4, max_chars: int = 20000) -> list[dict]:
    """Step-chunked history window (inspired by OpenAmika) for KV/prefix cache reuse.
    Advances start index only every `step` turns so consecutive prompts share an identical prefix.
    """
    n = len(all_turns)
    if n <= keep + step:
        chosen = list(all_turns)
    else:
        start = step * (-(-(n - keep - step) // step))
        chosen = list(all_turns[start:n])
    while len(chosen) > 1 and sum(len(str(m.get("content", ""))) for m in chosen) > max_chars:
        chosen = chosen[min(step, len(chosen) - 1) :]
    return chosen


def resolve_provider_client(cfg: dict) -> tuple[OpenAI, str, str]:
    """Resolves (OpenAI-compatible client, provider_name, model_name) from config/env."""
    provider = (os.getenv("LLM_PROVIDER") or cfg.get("llm_provider") or "").strip().lower()
    providers_file = ROOT / "config" / "providers.json"
    providers_cfg = {}
    if providers_file.exists():
        try:
            providers_cfg = json.loads(providers_file.read_text(encoding="utf-8")).get("providers", {})
        except Exception:
            providers_cfg = {}

    from riko import groq_pool
    if not provider:
        if groq_pool.has_groq_key() and not os.getenv("OPENAI_API_KEY"):
            provider = "groq"
        elif os.getenv("OPENROUTER_API_KEY") and not os.getenv("OPENAI_API_KEY"):
            provider = "openrouter"
        elif os.getenv("OPENAI_API_KEY"):
            provider = "openai"
        else:
            provider = "groq"

    p_info = providers_cfg.get(provider, {})
    base_url = cfg.get("llm_base_url") or p_info.get("base_url")
    env_key = p_info.get("env_key", "")
    api_key = groq_pool.get_active_key() if provider == "groq" else (os.getenv(env_key) if env_key else "ollama-local")
    if provider == "ollama":
        api_key = api_key or "ollama-local"
        model = os.getenv("OLLAMA_MODEL") or cfg.get("ollama_model") or p_info.get("default_model", "qwen2.5:7b")
    elif provider == "groq":
        model = os.getenv("GROQ_MODEL") or cfg.get("groq_model") or p_info.get("default_model", "openai/gpt-oss-120b")
    elif provider == "openrouter":
        model = os.getenv("OPENROUTER_MODEL") or cfg.get("openrouter_model") or p_info.get("default_model", "google/gemma-3-27b-it")
    elif provider == "alibaba":
        model = os.getenv("ALIBABA_MODEL") or cfg.get("alibaba_model") or p_info.get("default_model", "qwen-plus")
    else:
        model = cfg.get("model") or p_info.get("default_model", "gpt-4.1-mini")

    kwargs = {"api_key": api_key or "missing-key"}
    if base_url and provider != "openai":
        kwargs["base_url"] = base_url
    return OpenAI(**kwargs), provider, model

FUNCTION_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "play_youtube",
            "description": "Search and automatically play a video, music, stream, or topic on YouTube on senpai's PC.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "The search query, artist, song, or video title to play on YouTube."
                    }
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "open_application",
            "description": "Launch an application, program, folder, or website on senpai's computer (e.g. notepad, spotify, calculator, chrome, vs code, discord, steam, downloads, documents, etc.).",
            "parameters": {
                "type": "object",
                "properties": {
                    "target": {
                        "type": "string",
                        "description": "Name of the app, folder, or website to open."
                    }
                },
                "required": ["target"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_internet",
            "description": "Search the live web for real-time information, today's news, current weather, scores, or facts.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "The web search query."
                    }
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "control_system_media",
            "description": "Control computer volume, playback, or system actions on senpai's PC.",
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": [
                            "volume_up", "volume_down", "mute",
                            "pause_resume", "next_song", "previous_song",
                            "lock_pc", "screenshot", "close_tab", "close_window"
                        ],
                        "description": "The media or system control action to perform."
                    }
                },
                "required": ["action"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "save_diary_fact",
            "description": "Save an important personal fact about senpai to your persistent diary memory.",
            "parameters": {
                "type": "object",
                "properties": {
                    "fact": {
                        "type": "string",
                        "description": "The personal fact to remember about senpai."
                    }
                },
                "required": ["fact"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "look_through_camera",
            "description": "Turn on the webcam camera to look at senpai in real life to see their face, expression, outfit, or what they are holding.",
            "parameters": {
                "type": "object",
                "properties": {}
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "look_at_screen",
            "description": "Capture and visually inspect what is currently displayed on senpai's computer screen (open apps, websites, code, errors, text, or media).",
            "parameters": {
                "type": "object",
                "properties": {}
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "check_calendar",
            "description": "Check senpai's Google Calendar for scheduled events, appointments, meetings, or availability.",
            "parameters": {
                "type": "object",
                "properties": {
                    "days": {
                        "type": "integer",
                        "description": "Number of days ahead to look (e.g. 1 for today, 3 for upcoming days, 7 for the week). Defaults to 1."
                    }
                }
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "check_emails",
            "description": "Check senpai's Gmail for recent unread emails, or search emails for a specific topic, sender, or query.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Optional search query to filter emails (e.g. 'from:boss', 'meeting', 'project'). If omitted, fetches recent unread emails."
                    }
                }
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "control_room_lighting",
            "description": "Control senpai's physical room light or smart lamp via wireless Arduino/Bluetooth.",
            "parameters": {
                "type": "object",
                "properties": {
                    "state": {
                        "type": "string",
                        "enum": ["on", "off"],
                        "description": "Whether to turn the light 'on' or 'off'."
                    }
                },
                "required": ["state"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_light_status",
            "description": "Check whether senpai's room light is currently on or off, without changing anything.",
            "parameters": {
                "type": "object",
                "properties": {}
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "create_calendar_event",
            "description": "Book a new event on senpai's Google Calendar. Use this when senpai asks to schedule, add, or book something (e.g. 'schedule a dentist appointment tomorrow at 3 PM').",
            "parameters": {
                "type": "object",
                "properties": {
                    "summary": {
                        "type": "string",
                        "description": "Title of the event (e.g. 'Dentist appointment', 'Study session')."
                    },
                    "start_datetime": {
                        "type": "string",
                        "description": "Start date and time in ISO 8601 format, e.g. '2026-11-30T15:00:00'. Infer from senpai's natural language (e.g. 'tomorrow at 3 PM')."
                    },
                    "duration_mins": {
                        "type": "integer",
                        "description": "Duration of the event in minutes. Default to 60 if not specified."
                    },
                    "description": {
                        "type": "string",
                        "description": "Optional longer description or notes for the event."
                    }
                },
                "required": ["summary", "start_datetime"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "switch_outfit",
            "description": "Change Miso's clothes, costume, or avatar outfit (e.g. school uniform, casual hoodie, maid dress, summer dress).",
            "parameters": {
                "type": "object",
                "properties": {
                    "outfit_id": {
                        "type": "string",
                        "description": "The outfit identifier or style name (e.g. 'school_uniform', 'casual_hoodie', 'maid_dress', 'summer_dress')."
                    }
                },
                "required": ["outfit_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "run_sandboxed_utility",
            "description": "Write and safely run a lightweight Python micro-script or calculation utility inside the isolated sandbox directory.",
            "parameters": {
                "type": "object",
                "properties": {
                    "script_name": {
                        "type": "string",
                        "description": "Short descriptive filename for the script (e.g. 'fibonacci.py', 'calc_roi.py', 'word_count.py')."
                    },
                    "code": {
                        "type": "string",
                        "description": "The complete Python code to execute. Must not import os/subprocess/socket."
                    }
                },
                "required": ["script_name", "code"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "start_focus_mode",
            "description": "Start a dedicated study or focus session with Miso, complete with flashcard quizzing and distraction monitoring.",
            "parameters": {
                "type": "object",
                "properties": {
                    "duration_mins": {
                        "type": "integer",
                        "description": "Duration of focus session in minutes (e.g. 25 for pomodoro)."
                    },
                    "topic": {
                        "type": "string",
                        "description": "The study topic or subject (e.g. 'cs', 'general', 'hardware')."
                    }
                }
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "answer_flashcard",
            "description": "Answer the current study flashcard presented by Miso during a focus session.",
            "parameters": {
                "type": "object",
                "properties": {
                    "answer": {
                        "type": "string",
                        "description": "Your answer to the active flashcard question."
                    }
                },
                "required": ["answer"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "present_briefing_deck",
            "description": "Generate and present an interactive slide deck on 127.0.0.1:8080/deck for senpai.",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {
                        "type": "string",
                        "description": "Title of the slide deck."
                    },
                    "slides": {
                        "type": "array",
                        "description": "Array of slide objects, each with 'title' (string) and 'bullets' (array of strings).",
                        "items": {
                            "type": "object",
                            "properties": {
                                "title": {"type": "string"},
                                "bullets": {"type": "array", "items": {"type": "string"}}
                            },
                            "required": ["title", "bullets"]
                        }
                    }
                },
                "required": ["title", "slides"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "advance_briefing_slide",
            "description": "Advance or step back slides in the active briefing deck.",
            "parameters": {
                "type": "object",
                "properties": {
                    "direction": {
                        "type": "string",
                        "enum": ["next", "previous"],
                        "description": "Whether to go to 'next' slide or 'previous' slide."
                    }
                },
                "required": ["direction"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "triage_emails",
            "description": "Triage and classify unread Gmail messages by urgency level (Urgent vs Normal vs Newsletter).",
            "parameters": {
                "type": "object",
                "properties": {
                    "max_count": {
                        "type": "integer",
                        "description": "Maximum number of unread emails to inspect. Defaults to 6."
                    }
                }
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "create_gmail_draft",
            "description": "Draft an email reply or new message in senpai's Gmail (strictly creates a draft, never sends automatically).",
            "parameters": {
                "type": "object",
                "properties": {
                    "to": {
                        "type": "string",
                        "description": "Recipient email address."
                    },
                    "subject": {
                        "type": "string",
                        "description": "Subject of the email."
                    },
                    "body": {
                        "type": "string",
                        "description": "The email body content drafted by Miso."
                    }
                },
                "required": ["to", "subject", "body"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "play_chess_move",
            "description": "Analyze a chess position from FEN notation or recommend a move and evaluate material balance.",
            "parameters": {
                "type": "object",
                "properties": {
                    "fen": {
                        "type": "string",
                        "description": "Current board state in standard FEN notation."
                    },
                    "user_move": {
                        "type": "string",
                        "description": "Optional user move being considered (e.g. 'e4', 'Nf3')."
                    },
                    "player_side": {
                        "type": "string",
                        "enum": ["white", "black"],
                        "description": "Side the user is playing (default 'white')."
                    }
                },
                "required": ["fen"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "defuse_ktane_module",
            "description": "Provide Keep Talking and Nobody Explodes bomb defusal expert instructions for a module.",
            "parameters": {
                "type": "object",
                "properties": {
                    "module_type": {
                        "type": "string",
                        "enum": ["wires", "button", "simon_says"],
                        "description": "The bomb module name."
                    },
                    "wires": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "For wires module: list of wire colors in order from top to bottom."
                    },
                    "serial_last_digit": {
                        "type": "integer",
                        "description": "Last digit of the bomb serial number."
                    },
                    "color": {
                        "type": "string",
                        "description": "For button module: button color."
                    },
                    "label": {
                        "type": "string",
                        "description": "For button module: label text on button ('Abort', 'Detonate', 'Hold', 'Press')."
                    },
                    "batteries": {
                        "type": "integer",
                        "description": "Number of batteries on bomb casing."
                    },
                    "lit_car": {
                        "type": "boolean",
                        "description": "Whether CAR indicator is lit."
                    },
                    "lit_frk": {
                        "type": "boolean",
                        "description": "Whether FRK indicator is lit."
                    },
                    "flash_color": {
                        "type": "string",
                        "description": "For simon_says module: flashing color ('red', 'blue', 'green', 'yellow')."
                    },
                    "strikes": {
                        "type": "integer",
                        "description": "Current number of strikes on bomb (0, 1, or 2)."
                    },
                    "serial_has_vowel": {
                        "type": "boolean",
                        "description": "Whether serial number contains an English vowel (A, E, I, O, U)."
                    }
                },
                "required": ["module_type"]
            }
        }
    }
]


def execute_tool(tool_name: str, args_dict: dict) -> str:
    """Executes a function call requested by the LLM and returns the text result."""
    print(f"[action] {tool_name}: {args_dict}")
    from riko import consent
    consented, refusal_reason = consent.evaluate_consent(tool_name, args_dict)
    if not consented:
        return refusal_reason

    if tool_name == "play_youtube":
        q = args_dict.get("query", "popular anime music")
        res = tools.play_youtube_video(q)
        return f"Successfully opened and started playing '{res or q}' on YouTube on senpai's PC."
    elif tool_name == "open_application":
        t = args_dict.get("target", "")
        if "calendar" in t.lower():
            from riko import google_services
            if google_services.is_available():
                return google_services.get_upcoming_events(days=1)
        res = tools.detect_and_open_app(f"open {t}")
        return f"Successfully opened '{res or t}' on senpai's PC."
    elif tool_name == "check_calendar":
        from riko import google_services
        days = args_dict.get("days", 1) or 1
        if not google_services.is_available():
            return "Google Calendar is not connected yet. Tell senpai to place credentials.json in the project folder to connect."
        return google_services.get_upcoming_events(days=days)
    elif tool_name == "check_emails":
        from riko import google_services
        query = args_dict.get("query", "")
        if not google_services.is_available():
            return "Gmail is not connected yet. Tell senpai to place credentials.json in the project folder to connect."
        if query:
            return google_services.search_emails(query)
        return google_services.get_unread_emails()
    elif tool_name == "control_room_lighting":
        from riko import home_lighting
        st = args_dict.get("state", "on")
        res = home_lighting.set_light_state(st)
        if "successfully" in res.lower():
            memory.add_episode(f"Turned room light {st} via Bluetooth Arduino on COM8.", emotion="relaxed", tags=["hardware", "lighting", "arduino"])
        return res
    elif tool_name == "get_light_status":
        from riko import home_lighting
        return home_lighting.get_light_status()
    elif tool_name == "switch_outfit":
        from riko import wardrobe
        outfit_id = args_dict.get("outfit_id", "school_uniform")
        return wardrobe.switch_outfit(outfit_id)
    elif tool_name == "run_sandboxed_utility":
        from riko import sandbox
        name = args_dict.get("script_name", "utility.py")
        code = args_dict.get("code", "")
        return sandbox.execute_script(name, code)
    elif tool_name == "start_focus_mode":
        from riko import focus_guard
        mins = int(args_dict.get("duration_mins", 25) or 25)
        topic = args_dict.get("topic", "general")
        return focus_guard.start_focus_mode(mins, topic)
    elif tool_name == "answer_flashcard":
        from riko import focus_guard
        ans = args_dict.get("answer", "")
        ok, msg = focus_guard.check_flashcard_answer(ans)
        return msg
    elif tool_name == "present_briefing_deck":
        from riko import deck_presenter
        title = args_dict.get("title", "Briefing")
        slides = args_dict.get("slides", [])
        return deck_presenter.set_deck(title, slides)
    elif tool_name == "advance_briefing_slide":
        from riko import deck_presenter
        direction = args_dict.get("direction", "next")
        delta = 1 if direction == "next" else -1
        return deck_presenter.advance_slide(delta)
    elif tool_name == "triage_emails":
        from riko import google_services
        count = int(args_dict.get("max_count", 6) or 6)
        return google_services.triage_emails(count)
    elif tool_name == "create_gmail_draft":
        from riko import google_services
        to_addr = args_dict.get("to", "")
        subject = args_dict.get("subject", "")
        body = args_dict.get("body", "")
        return google_services.create_gmail_draft(to_addr, subject, body)
    elif tool_name == "play_chess_move":
        from riko import games
        fen = args_dict.get("fen", "")
        u_move = args_dict.get("user_move", "")
        p_side = args_dict.get("player_side", "white")
        return games.play_chess_move(fen, user_move=u_move, player_side=p_side)
    elif tool_name == "defuse_ktane_module":
        from riko import games
        mod = args_dict.get("module_type", "")
        kwargs = {k: v for k, v in args_dict.items() if k != "module_type"}
        return games.defuse_ktane_module(mod, **kwargs)
    elif tool_name == "create_calendar_event":
        from riko import google_services
        import datetime
        if not google_services.is_available():
            return "Google Calendar isn't connected yet, senpai. Place credentials.json in the project folder first."
        summary = args_dict.get("summary", "Event")
        start_str = args_dict.get("start_datetime", "")
        duration_mins = int(args_dict.get("duration_mins", 60) or 60)
        description = args_dict.get("description", "")
        try:
            start_dt = datetime.datetime.fromisoformat(start_str)
        except (ValueError, TypeError):
            return f"Couldn't parse the start time '{start_str}'. Please rephrase with a clear date and time, senpai."
        res = google_services.create_calendar_event(summary, start_dt, duration_mins, description)
        if "successfully" in res.lower() or "created" in res.lower():
            memory.add_episode(f"Booked calendar event '{summary}' at {start_str}.", emotion="caring", tags=["calendar", "schedule", "events"])
        return res
    elif tool_name == "search_internet":
        q = args_dict.get("query", "")
        res = tools.search_web(q)
        return res or "No relevant search results found."
    elif tool_name == "control_system_media":
        act = args_dict.get("action", "")
        mapping = {
            "volume_up": "volume up",
            "volume_down": "volume down",
            "mute": "mute",
            "pause_resume": "pause",
            "pause": "pause",
            "stop": "stop the music",
            "stop_music": "stop the music",
            "close_video": "close video",
            "next_song": "next song",
            "previous_song": "previous song",
            "lock_pc": "lock my pc",
            "screenshot": "take a screenshot and save",
            "close_tab": "close tab",
            "close_window": "close window"
        }
        res = tools.control_media(mapping.get(act, act))
        if act == "screenshot":
            screen_desc = _describe_screen_with_vision()
            if screen_desc:
                return f"Successfully {res or act} on senpai's PC.\nVisual contents of senpai's screen: {screen_desc}"
        return f"Successfully {res or act} on senpai's PC."
    elif tool_name == "save_diary_fact":
        fact = args_dict.get("fact", "")
        memory.add_fact(fact)
        memory.add_episode(f"Recorded fact: '{fact}'", emotion="happy", tags=["diary", "fact"])
        return f"Saved '{fact}' to your permanent diary."
    elif tool_name == "look_through_camera":
        camera_b64 = tools.capture_camera_base64()
        if camera_b64:
            return "Successfully captured a photo of senpai through the webcam camera."
        return "Could not access the webcam camera."
    elif tool_name == "look_at_screen":
        screen_desc = _describe_screen_with_vision()
        if screen_desc:
            return f"Visual contents of senpai's screen right now:\n{screen_desc}"
        return "Could not capture the computer screen right now."
    return "Action completed."


def _describe_screen_with_vision() -> str:
    """Capture the primary screen and summarize its visible contents via Groq vision."""
    screen_b64 = tools.capture_screen_base64()
    if not screen_b64:
        return ""
    try:
        resp = groq_pool.call_with_rotation(
            lambda gc: gc.chat.completions.create(
                model="qwen/qwen3.8-27b",
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "text",
                                "text": (
                                    "Describe clearly and concisely what is currently on this computer screen: "
                                    "active application/website, visible text, code, error messages, media, or UI."
                                ),
                            },
                            {
                                "type": "image_url",
                                "image_url": {"url": f"data:image/jpeg;base64,{screen_b64}"},
                            },
                        ],
                    }
                ],
                max_tokens=320,
            )
        )
        return (resp.choices[0].message.content or "").strip()
    except Exception as e:
        print(f"[llm] screen vision error: {e}")
        return ""


def check(cfg):
    provider = (os.getenv("LLM_PROVIDER") or cfg.get("llm_provider") or "").strip().lower()
    if provider == "ollama":
        return
    from riko import groq_pool
    has_openai = bool(os.getenv("OPENAI_API_KEY"))
    has_groq = groq_pool.has_groq_key()
    has_openrouter = bool(os.getenv("OPENROUTER_API_KEY"))
    has_alibaba = bool(os.getenv("DASHSCOPE_API_KEY"))
    if not (has_openai or has_groq or has_openrouter or has_alibaba):
        sys.exit("[setup] Set OPENAI_API_KEY, GROQ_API_KEY, OPENROUTER_API_KEY, or llm_provider: ollama.")


def surface_react(user_text: str, cfg: dict) -> dict:
    """Dual-brain fast Surface check: decides mode ('say' | 'think' | 'say+think') and optional instant reaction."""
    t = (user_text or "").strip().lower()
    if not t:
        return {"mode": "think", "reply": ""}
    if t in {"hi", "hello", "hey", "yo", "hii", "sup", "good morning", "good night"}:
        return {"mode": "say+think", "reply": "[happy:2] Hey!"}
    if any(w in t for w in ["wait", "stop", "hold on", "nevermind"]):
        return {"mode": "say", "reply": "[surprised:2] Huh? Okay, stopping!"}
    return {"mode": "think", "reply": ""}


def reply(user_text, cfg, image_b64=None, audio_bytes=None, save_to_history=True, my_partial: str = ""):
    _active_cancel_event.clear()
    _turn_start = time.monotonic()
    if my_partial:
        user_text = format_barge_in_prompt(user_text, my_partial)
    # Auto-detect synthetic system instructions e.g. [Real-World Companion Event: ...] or [Temporal Context: ...]
    if isinstance(user_text, str) and user_text.strip().startswith("["):
        save_to_history = False

    history_path = ROOT / cfg.get("history_file", "chat_history.json")
    history = json.loads(history_path.read_text(encoding="utf-8")) if history_path.exists() else []

    # Clean any old synthetic system instructions from user role to keep in-context learning pristine
    clean_history = [
        m for m in history
        if not (m.get("role") == "user" and isinstance(m.get("content"), str) and m.get("content", "").strip().startswith("["))
    ]
    if len(clean_history) != len(history):
        history = clean_history
        try:
            history_path.write_text(json.dumps(history, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    if save_to_history:
        history.append({"role": "user", "content": user_text})

    from riko import groq_pool
    groq_key = groq_pool.get_active_key()
    openai_key = os.getenv("OPENAI_API_KEY")

    # ── TIER 1: FAST PRE-MATCH (0ms delay for common direct commands) ──
    mem_action, mem_details = memory.detect_memory_action(user_text)
    mem_context = ""
    if mem_action == "saved":
        mem_context = f"\n[System Event: You just saved '{mem_details}' into your long-term personal diary about senpai. Confirm it affectionately in 1 short sentence!]"
    elif mem_action == "cleared":
        mem_context = f"\n[System Event: You just cleared your diary memory as senpai requested. Confirm in 1 short sentence!]"
    elif mem_action == "inquire":
        mem_context = f"\n[System Event: {mem_details}\nTell senpai what you remember about them in your snarky persona! Keep it short 1-3 sentences.]"

    media_action = None
    media_context = ""
    if not mem_action:
        media_action = tools.control_media(user_text)
        if media_action:
            print(f"[action] Media: {media_action}")
            media_context = f"\n[System Event: You just successfully {media_action} on senpai's computer. Playfully confirm it in 1 short sentence!]"

    music_vibe = None
    music_context = ""

    app_opened = None
    app_context = ""
    if not mem_action and not media_action and not music_vibe:
        app_opened = tools.detect_and_open_app(user_text)
        if app_opened:
            print(f"[action] App: {app_opened}")
            app_context = f"\n[System Event: You just successfully opened '{app_opened}' on senpai's computer. Playfully confirm it in 1 short sentence!]"

    # Minigame check (Rock Paper Scissors, Coin Flip, Dice)
    game_result = None
    game_context = ""
    if not mem_action and not media_action and not music_vibe and not app_opened:
        game_result = tools.detect_minigame(user_text)
        if game_result:
            print(f"[minigame] {game_result}")
            game_context = f"\n[System Event: Minigame result: {game_result}. React to senpai with playful anime banter in 1 short sentence!]"

    # Wardrobe / Avatar switch check
    avatar_context = ""
    if not mem_action and not media_action and not music_vibe and not app_opened and not game_result:
        switched_name = tools.detect_avatar_switch(user_text)
        if switched_name:
            from riko import viewer
            ok = viewer.switch_avatar(switched_name)
            if ok:
                avatar_context = f"\n[System Event: You just successfully changed into your '{switched_name}' avatar outfit! Show off your new look in 1 short sentence!]"
            else:
                avatar_context = f"\n[System Event: Senpai asked you to change into '{switched_name}', but that .vrm file was not found in character_files/avatars/. Playfully tell senpai to drop the file into character_files/avatars!]"

    # Voice model switch check
    voice_context = ""
    if not mem_action and not media_action and not music_vibe and not app_opened and not game_result and not avatar_context:
        voice_switched = tools.detect_voice_switch(user_text, cfg)
        if voice_switched:
            voice_context = f"\n[System Event: You just {voice_switched}! Greet senpai in your new voice tone in 1 short playful sentence!]"

    # Sentry Mode check
    sentry_context = ""
    if not mem_action and not media_action and not music_vibe and not app_opened and not game_result and not avatar_context and not voice_context:
        sentry_res = tools.detect_sentry_command(user_text, cfg)
        if sentry_res:
            sentry_context = f"\n[System Event: {sentry_res} Confirm in 1 short sassy sentence!]"

    # Workout Coach check
    workout_context = ""
    if not mem_action and not media_action and not music_vibe and not app_opened and not game_result and not avatar_context and not voice_context and not sentry_context:
        workout_res = tools.detect_workout_command(user_text, cfg)
        if workout_res:
            workout_context = f"\n[System Event: {workout_res} Motivate or roast senpai in 1 short sentence!]"

    # Face Enrollment check
    face_context = ""
    if not mem_action and not media_action and not music_vibe and not app_opened and not game_result and not avatar_context and not voice_context and not sentry_context and not workout_context:
        face_res = tools.detect_face_command(user_text)
        if face_res:
            face_context = f"\n[System Event: {face_res} Confirm in 1 short playful sentence!]"

    # Voice Enrollment check
    voice_enroll_context = ""
    if not mem_action and not media_action and not music_vibe and not app_opened and not game_result and not avatar_context and not voice_context and not sentry_context and not workout_context and not face_context:
        voice_res = tools.detect_voice_command(user_text, audio_input=audio_bytes)
        if voice_res:
            voice_enroll_context = f"\n[System Event: {voice_res} Confirm in 1 short playful sentence!]"

    # Alarm & Timer check
    alarm_context = ""
    if not mem_action and not media_action and not music_vibe and not app_opened and not game_result and not avatar_context and not voice_context and not sentry_context and not workout_context and not face_context and not voice_enroll_context:
        alarm_res = tools.detect_alarm_command(user_text, cfg)
        if alarm_res:
            alarm_context = f"\n[System Event: {alarm_res} Confirm in 1 short snarky sentence!]"

    # Google Workspace (Gmail & Calendar) check
    google_context = ""
    if not mem_action and not media_action and not music_vibe and not app_opened and not game_result and not avatar_context and not voice_context and not sentry_context and not workout_context and not face_context and not voice_enroll_context and not alarm_context:
        google_res = tools.detect_google_command(user_text, cfg)
        if google_res:
            google_context = f"\n[System Event: {google_res} Summarize or respond naturally to senpai with your witty tsundere personality!]"

    # Co-Watching check
    cowatch_context = ""
    if not mem_action and not media_action and not music_vibe and not app_opened and not game_result and not avatar_context and not voice_context and not sentry_context and not workout_context and not face_context and not voice_enroll_context and not alarm_context and not google_context:
        cowatch_res = tools.detect_cowatch_command(user_text, cfg)
        if cowatch_res:
            cowatch_context = f"\n[System Event: {cowatch_res} Confirm in 1 short sentence!]"

    # Locomotion & Movement check (walk, sit, stand, dance, stretch, spin)
    locomotion_context = ""
    if not mem_action and not media_action and not music_vibe and not app_opened and not game_result and not avatar_context and not voice_context and not sentry_context and not workout_context and not face_context and not voice_enroll_context and not alarm_context and not google_context and not cowatch_context:
        locomotion_res = tools.detect_locomotion_command(user_text)
        if locomotion_res:
            locomotion_context = f"\n[System Event: You just {locomotion_res}! Playfully confirm in 1 short sassy sentence while performing this movement!]"

    # Camera Vision request (webcam 2-frame motion burst or direct image attachment)
    camera_b64 = [image_b64] if image_b64 else []
    if not camera_b64 and not mem_action and not media_action and not music_vibe and not app_opened and not game_result and not avatar_context and not voice_context and not sentry_context and not workout_context and not face_context and not voice_enroll_context and not alarm_context and not google_context and not cowatch_context and not locomotion_context and tools.should_capture_camera(user_text):
        print("[action] Checking camera (2-frame burst)...")
        camera_b64 = tools.capture_camera_burst_base64(count=2, gap=0.5)

    # Screen Vision request (desktop)
    screen_b64 = None
    if not mem_action and not media_action and not music_vibe and not app_opened and not game_result and not avatar_context and not voice_context and not sentry_context and not workout_context and not face_context and not voice_enroll_context and not alarm_context and not google_context and not cowatch_context and not locomotion_context and not camera_b64 and tools.should_capture_screen(user_text):
        print("[action] Checking screen...")
        screen_b64 = tools.capture_screen_base64()

    search_context = ""
    if not mem_action and not media_action and not music_vibe and not app_opened and not game_result and not avatar_context and not voice_context and not sentry_context and not workout_context and not face_context and not voice_enroll_context and not alarm_context and not google_context and not cowatch_context and not locomotion_context and not camera_b64 and not screen_b64 and tools.should_search_web(user_text):
        print(f"[action] Searching web: {user_text}...")
        search_results = tools.search_web(user_text)
        if search_results:
            search_context = f"\n[Live Web Results:\n{search_results}\nUse the above live information if relevant to answer accurately.]\n"

    # Did any Tier 1 trigger take immediate action?
    fast_action_taken = bool(mem_action or media_action or music_vibe or app_opened or game_context or avatar_context or voice_context or sentry_context or workout_context or face_context or voice_enroll_context or alarm_context or google_context or cowatch_context or locomotion_context or camera_b64 or screen_b64 or search_context)

    # System prompt enriched with permanent diary memory facts, relationship stage, evidence recall, and visual context
    stage_info = memory.get_relationship_stage()
    stage_prompt = f"\n[Relationship Stage: {stage_info['name']} ({stage_info['tone']})]\n"
    evidence_ctx = ""
    try:
        from riko import vector_memory
        evidence_ctx = vector_memory.get_evidence_context(user_text, top_k=3)
    except Exception:
        pass

    desktop_ctx = tools.get_desktop_awareness_context()
    effective_system_prompt = (
        cfg["system_prompt"]
        + stage_prompt
        + memory.get_memory_context()
        + evidence_ctx
        + memory.get_visual_context_prompt()
        + (f"\n{desktop_ctx}" if desktop_ctx else "")
    )

    # Step-chunked window for prefix-cache stability
    base_window = history_window(history, keep=MAX_HISTORY_TURNS, step=4)
    if save_to_history:
        context_window = base_window
    else:
        context_window = [m.copy() for m in base_window] + [{"role": "user", "content": user_text}]

    explicit_provider = (os.getenv("LLM_PROVIDER") or cfg.get("llm_provider") or "").strip().lower()
    use_groq = bool(groq_key and (not openai_key or explicit_provider == "groq") and explicit_provider not in ("ollama", "openrouter", "alibaba"))

    if not use_groq:
        try:
            if explicit_provider in ("ollama", "openrouter", "alibaba"):
                client, _, active_model = resolve_provider_client(cfg)
            else:
                client = OpenAI(api_key=openai_key)
                active_model = cfg["model"]
            if fast_action_taken:
                extra_info = mem_context or media_context or music_context or app_context or game_context or avatar_context or voice_context or sentry_context or workout_context or face_context or voice_enroll_context or alarm_context or google_context or cowatch_context or locomotion_context or search_context
                formatted_window = [m.copy() for m in context_window]
                if extra_info:
                    formatted_window[-1]["content"] = formatted_window[-1]["content"] + extra_info
                res = client.chat.completions.create(
                    model=active_model,
                    messages=[{"role": "system", "content": effective_system_prompt}] + formatted_window,
                )
                answer = res.choices[0].message.content
            else:
                messages = [{"role": "system", "content": effective_system_prompt}] + context_window
                res = client.chat.completions.create(
                    model=active_model,
                    messages=messages,
                    tools=FUNCTION_TOOLS,
                    tool_choice="auto",
                )
                msg = res.choices[0].message
                if msg.tool_calls:
                    messages.append(msg)
                    for tc in msg.tool_calls:
                        args = json.loads(tc.function.arguments) if isinstance(tc.function.arguments, str) else tc.function.arguments
                        tool_res = execute_tool(tc.function.name, args)
                        messages.append({
                            "role": "tool",
                            "tool_call_id": tc.id,
                            "content": tool_res
                        })
                    res2 = client.chat.completions.create(
                        model=active_model,
                        messages=messages,
                        tools=FUNCTION_TOOLS
                    )
                    answer = res2.choices[0].message.content
                else:
                    answer = msg.content
        except Exception as e:
            if ("insufficient_quota" in str(e) or "429" in str(e)) and groq_key:
                print("[llm] OpenAI quota exhausted. Automatically falling back to Groq...")
                use_groq = True
            else:
                raise e

    if use_groq:
        from riko import groq_pool

        if camera_b64 or screen_b64:
            img_list = camera_b64 if camera_b64 else [screen_b64]
            context_instruction = (
                "[Here are 2 sequential webcam frames (~0.5s apart) showing live motion. React to Utkarsh (face, expression, posture, movement, or objects) in your snarky, cute anime persona! Respond naturally in 3-5 lively sentences.]"
                if camera_b64 and len(img_list) > 1
                else (
                    "[Here is a live photo captured from Utkarsh's webcam camera. React to Utkarsh (face, hair, expressions, clothes, what they are holding, or room) in your snarky, cute anime persona! Respond naturally in 3-5 lively sentences.]"
                    if camera_b64
                    else "[Here is a screenshot of Utkarsh's computer screen. React to what you see on the screen in your snarky persona! Respond naturally in 3-5 lively sentences.]"
                )
            )
            vision_messages = [{"role": "system", "content": effective_system_prompt}]
            # Ground the visual observation in recent conversation history so Riko remembers context
            if context_window:
                prior_context = context_window[:-1] if context_window and context_window[-1].get("content") == user_text else context_window
                for m in prior_context[-6:]:
                    c = m.get("content", "")
                    if isinstance(c, str):
                        vision_messages.append({"role": m.get("role", "user"), "content": c})

            vision_content = [{"type": "text", "text": f"{user_text}\n\n{context_instruction}"}]
            for frame_b64 in img_list:
                vision_content.append({
                    "type": "image_url",
                    "image_url": {"url": f"data:image/jpeg;base64,{frame_b64}"}
                })
            vision_messages.append({"role": "user", "content": vision_content})
            chat_completion = groq_pool.call_with_rotation(
                lambda gc: gc.chat.completions.create(
                    model="qwen/qwen3.8-27b",
                    messages=vision_messages,
                )
            )
            answer = chat_completion.choices[0].message.content
        elif fast_action_taken:
            # Fast-path: action already performed, 1 fast roundtrip
            messages = [{"role": "system", "content": effective_system_prompt}]
            extra_info = mem_context or media_context or music_context or app_context or game_context or avatar_context or voice_context or sentry_context or workout_context or face_context or voice_enroll_context or alarm_context or google_context or cowatch_context or locomotion_context or search_context
            formatted_window = [m.copy() for m in context_window]
            if extra_info:
                formatted_window[-1]["content"] = formatted_window[-1]["content"] + extra_info
            messages.extend(formatted_window)

            model_name = os.getenv("GROQ_MODEL", cfg.get("groq_model", "openai/gpt-oss-120b"))
            try:
                chat_completion = groq_pool.call_with_rotation(
                    lambda gc: gc.chat.completions.create(
                        model=model_name,
                        messages=messages,
                        tools=FUNCTION_TOOLS,
                        tool_choice="auto",
                        max_tokens=650,
                        presence_penalty=0.40,
                        frequency_penalty=0.55
                    )
                )
                msg = chat_completion.choices[0].message
                answer = msg.content or "Done!"
            except Exception as e:
                chat_completion = groq_pool.call_with_rotation(
                    lambda gc: gc.chat.completions.create(
                        model=model_name,
                        messages=messages,
                        max_tokens=650,
                        presence_penalty=0.40,
                        frequency_penalty=0.55
                    )
                )
                answer = chat_completion.choices[0].message.content
        else:
            # ── TIER 2: NATIVE LLM FUNCTION CALLING ──
            messages = [{"role": "system", "content": effective_system_prompt}]
            messages.extend(context_window)

            model_name = os.getenv("GROQ_MODEL", cfg.get("groq_model", "openai/gpt-oss-120b"))
            
            try:
                chat_completion = groq_pool.call_with_rotation(
                    lambda gc: gc.chat.completions.create(
                        model=model_name,
                        messages=messages,
                        max_tokens=650,
                        presence_penalty=0.35,
                        frequency_penalty=0.25,
                        tools=FUNCTION_TOOLS,
                        tool_choice="auto",
                    )
                )
                msg = chat_completion.choices[0].message
            except Exception as e:
                # Fallback if tool formatting error occurred
                print(f"[llm fallback note] {e}")
                chat_completion = groq_pool.call_with_rotation(
                    lambda gc: gc.chat.completions.create(
                        model=model_name,
                        messages=messages,
                        max_tokens=650,
                        presence_penalty=0.40,
                        frequency_penalty=0.55
                    )
                )
                msg = chat_completion.choices[0].message

            if msg.tool_calls:
                messages.append(msg)
                for tc in msg.tool_calls:
                    args = json.loads(tc.function.arguments) if isinstance(tc.function.arguments, str) else tc.function.arguments
                    tool_output = execute_tool(tc.function.name, args)
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": tool_output
                    })
                # Second quick roundtrip to generate spoken answer from tool output
                chat_completion_2 = groq_pool.call_with_rotation(
                    lambda gc: gc.chat.completions.create(
                        model=model_name,
                        messages=messages,
                        tools=FUNCTION_TOOLS,
                        max_tokens=650,
                        presence_penalty=0.40,
                        frequency_penalty=0.55
                    )
                )
                answer = chat_completion_2.choices[0].message.content
            else:
                answer = msg.content

    # Collapse degenerate repeating symbol loops (e.g. musical notes or punctuation spam)
    if answer:
        answer = re.sub(r"([♪♫♬♩*#_~•\.\s]){3,}", r"\1\1", answer)
        answer = re.sub(r"(\b\w+\b)(?:\s+\1){3,}", r"\1 \1", answer, flags=re.IGNORECASE)

    # Dynamic fallback guard if answer returned empty or blank or just tags
    if not answer or not answer.strip() or len(tags.strip_reply_tags(answer)) < 4:
        fb_text, fb_emo = memory.get_conversational_fallback(user_text)
        answer = f"[{fb_emo}:2] {fb_text}"

    if save_to_history:
        history.append({"role": "assistant", "content": answer})
        history_path.write_text(json.dumps(history, indent=2, ensure_ascii=False), encoding="utf-8")
        try:
            from riko import vector_memory
            vector_memory.add_memory_record(f"User: {user_text} | Miso: {tags.strip_reply_tags(answer)}", source="chat")
        except Exception:
            pass

    try:
        from riko import usage_ledger
        prov = "groq" if use_groq else (cfg.get("llm_provider") or "openai")
        mdl = cfg.get("groq_model", "openai/gpt-oss-120b") if use_groq else cfg.get("model", "gpt-4.1-mini")
        usage_ledger.record_usage(
            provider=prov,
            model=mdl,
            prompt_tokens=max(1, len(effective_system_prompt + user_text) // 4),
            completion_tokens=max(1, len(answer or "") // 4),
            latency_ms=(time.monotonic() - _turn_start) * 1000.0,
            role="deep",
        )
    except Exception:
        pass
    return answer


def reply_stream(user_text: str, cfg: dict, audio_bytes: bytes = None):
    """Streaming variant of reply: yields token deltas as they arrive from the LLM."""
    from riko import groq_pool
    openai_key = os.getenv("OPENAI_API_KEY")
    groq_key = groq_pool.get_active_key()
    if not openai_key and not groq_key:
        sys.exit("[setup] No API key found. Add OPENAI_API_KEY or GROQ_API_KEY to your .env file.")

    history_path = ROOT / cfg.get("history_file", "chat_history.json")
    history = []
    if history_path.exists():
        try:
            history = json.loads(history_path.read_text(encoding="utf-8"))
            clean_history = [
                m for m in history
                if not (m.get("role") == "user" and isinstance(m.get("content"), str) and m.get("content", "").strip().startswith("["))
            ]
            if len(clean_history) != len(history):
                history = clean_history
                history_path.write_text(json.dumps(history, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    history.append({"role": "user", "content": user_text})

    mem_action, mem_summary = memory.detect_memory_action(user_text)
    mem_context = f"\n[System Event: You just {mem_action} senpai's personal information: '{mem_summary}'. Acknowledge it playfully in 1 short sentence!]" if mem_action else ""

    media_action = tools.control_media(user_text)
    media_context = f"\n[System Event: You just successfully {media_action} on senpai's computer. Playfully confirm it in 1 short sentence!]" if media_action else ""

    music_vibe = None
    music_context = ""
    if not mem_action and not media_action:
        music_vibe = tools.detect_and_play_music(user_text)
        if music_vibe:
            music_context = f"\n[System Event: You just searched and started playing {music_vibe} on senpai's computer. Playfully confirm that you put it on for them in 1 short sentence!]"

    app_opened = None
    app_context = ""
    if not mem_action and not media_action and not music_vibe:
        app_opened = tools.detect_and_open_app(user_text)
        if app_opened:
            app_context = f"\n[System Event: You just successfully opened '{app_opened}' on senpai's computer. Playfully confirm it in 1 short sentence!]"

    game_result = None
    game_context = ""
    if not mem_action and not media_action and not music_vibe and not app_opened:
        game_result = tools.detect_minigame(user_text)
        if game_result:
            game_context = f"\n[System Event: Minigame result: {game_result}. React to senpai with playful anime banter in 1 short sentence!]"

    extra_info = mem_context or media_context or music_context or app_context or game_context
    fast_action_taken = bool(extra_info)

    desktop_ctx = tools.get_desktop_awareness_context()
    effective_system_prompt = (
        cfg["system_prompt"]
        + memory.get_memory_context()
        + memory.get_visual_context_prompt()
        + (f"\n{desktop_ctx}" if desktop_ctx else "")
    )
    context_window = history[-MAX_HISTORY_TURNS:] if len(history) > MAX_HISTORY_TURNS else history
    formatted_window = [m.copy() for m in context_window]
    if fast_action_taken and extra_info:
        formatted_window[-1]["content"] = formatted_window[-1]["content"] + extra_info

    messages = [{"role": "system", "content": effective_system_prompt}] + formatted_window

    use_groq = bool(groq_key and (not openai_key or cfg.get("llm_provider") == "groq"))
    model_name = os.getenv("GROQ_MODEL", cfg.get("groq_model", "openai/gpt-oss-120b")) if use_groq else cfg["model"]

    if use_groq:
        stream = groq_pool.call_with_rotation(
            lambda gc: gc.chat.completions.create(
                model=model_name,
                messages=messages,
                stream=True,
            )
        )
    else:
        client = OpenAI(api_key=openai_key)
        stream = client.chat.completions.create(
            model=model_name,
            messages=messages,
            stream=True,
        )

    accumulated = []
    for chunk in stream:
        delta = chunk.choices[0].delta.content if (chunk.choices and chunk.choices[0].delta) else None
        if delta:
            accumulated.append(delta)
            yield delta

    full_text = "".join(accumulated)
    if full_text:
        parsed = tags.parse_reply_tags(full_text)
        if parsed.affection_delta != 0:
            memory.update_affection(parsed.affection_delta)


if __name__ == "__main__":
    from riko.config import load_config
    cfg = load_config()
    check(cfg)
    print("Testing hybrid reply:")
    print("Riko:", reply("Can you check what is the capital of Japan?", cfg))
