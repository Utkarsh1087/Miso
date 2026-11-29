"""Interactive HTML Slide Deck Presenter and Briefing Engine for Miso."""
import json
import threading
from typing import List, Dict, Any

_deck_lock = threading.RLock()
_current_deck: Dict[str, Any] = {
    "title": "Welcome Briefing",
    "slides": [
        {"title": "Miso Desktop Companion", "bullets": ["High-agency autonomous AI waifu", "Embodied Windows PC roommate"]},
    ],
    "current_index": 0
}


def set_deck(title: str, slides: List[Dict[str, Any]]) -> str:
    """Sets the active briefing deck."""
    global _current_deck
    with _deck_lock:
        _current_deck = {
            "title": title.strip() or "Briefing",
            "slides": slides if isinstance(slides, list) and slides else [{"title": title, "bullets": []}],
            "current_index": 0
        }
    from riko import memory
    memory.add_episode(
        f"Generated briefing slide deck: '{title}' ({len(slides)} slides).",
        emotion="smug",
        tags=["deck", "presentation", "briefing"]
    )
    return f"Briefing deck '{title}' is ready and projected on 127.0.0.1:8080/deck! I'll guide you through the slides, senpai!"


def get_deck() -> Dict[str, Any]:
    with _deck_lock:
        return dict(_current_deck)


def advance_slide(delta: int = 1) -> str:
    """Advances or steps back the active slide index."""
    global _current_deck
    with _deck_lock:
        idx = _current_deck.get("current_index", 0) + delta
        max_idx = len(_current_deck.get("slides", [])) - 1
        _current_deck["current_index"] = max(0, min(max_idx, idx))
        curr = _current_deck["slides"][_current_deck["current_index"]]
        return f"Now viewing slide {_current_deck['current_index'] + 1}/{len(_current_deck['slides'])}: '{curr.get('title', '')}'."


def render_deck_html() -> str:
    deck = get_deck()
    slides_json = json.dumps(deck.get("slides", []))
    title = deck.get("title", "Briefing Deck")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>{title} — Miso Briefing</title>
  <style>
    body {{
      margin: 0;
      background: linear-gradient(135deg, #0f172a 0%, #1e1e2f 100%);
      color: #f8fafc;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      min-height: 100vh;
      overflow: hidden;
    }}
    .deck-container {{
      width: 82%;
      max-width: 900px;
      min-height: 480px;
      background: rgba(255, 255, 255, 0.06);
      backdrop-filter: blur(20px);
      border: 1px solid rgba(255, 255, 255, 0.12);
      border-radius: 24px;
      padding: 40px 50px;
      box-shadow: 0 20px 50px rgba(0, 0, 0, 0.4);
      display: flex;
      flex-direction: column;
      justify-content: space-between;
    }}
    h1 {{ font-size: 38px; margin-top: 0; color: #a5b4fc; }}
    ul {{ font-size: 22px; line-height: 1.8; color: #e2e8f0; }}
    .controls {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-top: 20px;
      font-size: 14px;
      color: #94a3b8;
    }}
    .btn {{
      background: #4f46e5;
      color: white;
      border: none;
      padding: 8px 18px;
      border-radius: 12px;
      cursor: pointer;
      font-size: 14px;
      transition: background 0.2s;
    }}
    .btn:hover {{ background: #4338ca; }}
  </style>
</head>
<body>
  <div class="deck-container">
    <div>
      <div id="deck-meta" style="font-size:12px; text-transform:uppercase; letter-spacing:1px; color:#818cf8; margin-bottom:8px;">Miso Briefing Mode</div>
      <h1 id="slide-title">Loading...</h1>
      <ul id="slide-bullets"></ul>
    </div>
    <div class="controls">
      <button class="btn" onclick="prev()">← Previous</button>
      <span id="slide-counter">1 / 1</span>
      <button class="btn" onclick="next()">Next →</button>
    </div>
  </div>
  <script>
    const slides = {slides_json};
    let current = {deck.get("current_index", 0)};
    function render() {{
      if (!slides.length) return;
      const s = slides[current];
      document.getElementById('slide-title').textContent = s.title || '';
      const ul = document.getElementById('slide-bullets');
      ul.innerHTML = '';
      (s.bullets || []).forEach(b => {{
        const li = document.createElement('li');
        li.textContent = b;
        ul.appendChild(li);
      }});
      document.getElementById('slide-counter').textContent = (current + 1) + ' / ' + slides.length;
    }}
    function prev() {{ if (current > 0) {{ current--; render(); }} }}
    function next() {{ if (current < slides.length - 1) {{ current++; render(); }} }}
    window.addEventListener('keydown', (e) => {{
      if (e.key === 'ArrowRight' || e.key === ' ') next();
      if (e.key === 'ArrowLeft') prev();
    }});
    render();
    setInterval(async () => {{
      try {{
        const r = await fetch('/api/deck_status');
        const d = await r.json();
        if (d.current_index !== current) {{ current = d.current_index; render(); }}
      }} catch {{}}
    }}, 1500);
  </script>
</body>
</html>"""
