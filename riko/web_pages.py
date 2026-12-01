"""Web Control Center HTML renderers: /flow (Architecture Map), /tools (MCP & IoT), /setup (Config & Memory)."""
from __future__ import annotations

import json


def render_flow_html() -> str:
    return """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"><title>Miso /flow — Live Architecture Map</title>
<style>
  body { margin:0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; background:#0f172a; color:#e2e8f0; }
  header { padding:16px 24px; background:#1e293b; display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid #334155; }
  nav a { color:#93c5fd; margin-left:16px; text-decoration:none; font-weight:500; }
  .grid { display:grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap:16px; padding:24px; }
  .card { background:#1e293b; border:1px solid #334155; border-radius:12px; padding:16px; }
  .card h3 { margin:0 0 8px 0; font-size:15px; color:#f8fafc; }
  .badge { display:inline-block; padding:2px 8px; border-radius:999px; font-size:11px; background:#065f46; color:#a7f3d0; }
  .badge.warn { background:#92400e; color:#fde68a; }
  pre { background:#0f172a; padding:10px; border-radius:8px; font-size:12px; overflow:auto; }
</style>
</head>
<body>
<header>
  <div><b>Miso Control Plane</b> — Live Architecture Map (<code>/flow</code>)</div>
  <nav>
    <a href="/flow">/flow</a>
    <a href="/tools">/tools</a>
    <a href="/setup">/setup</a>
    <a href="/">3D Stage</a>
  </nav>
</header>
<div class="grid">
  <div class="card"><h3>3D VRM & WebSocket Transport</h3><div id="ws-status" class="badge">HTTP :8080 + WS :8081</div><p>Atomic <code>{audio, emotion, gesture}</code> push + <code>my_partial</code> barge-in.</p></div>
  <div class="card"><h3>Brain & Usage Ledger</h3><div id="usage-box">Loading...</div></div>
  <div class="card"><h3>Relationship Stage</h3><div id="rel-box">Loading...</div></div>
  <div class="card"><h3>MCP Helpers & IoT</h3><div id="tools-box">Loading...</div></div>
  <div class="card" style="grid-column:1/-1"><h3>Pre-Flight Health</h3><pre id="preflight-box">Loading...</pre></div>
</div>
<script>
async function refresh() {
  try {
    const [u, r, t, p] = await Promise.all([
      fetch('/api/usage').then(x => x.json()),
      fetch('/api/relationship_stage').then(x => x.json()),
      fetch('/api/tools_status').then(x => x.json()),
      fetch('/api/preflight').then(x => x.json()),
    ]);
    const tot = u.totals || {};
    document.getElementById('usage-box').innerHTML = `<p>Turns: <b>${tot.turns_count||0}</b> | Tokens: <b>${(tot.prompt_tokens||0)+(tot.completion_tokens||0)}</b> | Cost: <b>$${(tot.cost_usd||0).toFixed(4)}</b></p>`;
    document.getElementById('rel-box').innerHTML = `<p>Stage: <b>${r.current?.name||'--'}</b> (Affection: ${r.current?.affection??'--'})<br><small>${r.current?.tone||''}</small></p>`;
    document.getElementById('tools-box').innerHTML = `<p>MCP Enabled: <b>${t.enabled}</b> | Running Jobs: <b>${(t.jobs||[]).length}</b> | IoT Consent: <b>${t.iot_consent_accepted}</b></p>`;
    document.getElementById('preflight-box').textContent = JSON.stringify(p, null, 2);
  } catch (e) { console.error(e); }
}
refresh();
setInterval(refresh, 4000);
</script>
</body></html>"""


def render_tools_html(disclaimer_md: str = "") -> str:
    safe_disc = json.dumps(disclaimer_md or "Accept IoT safety notice before toggling MQTT/Home Assistant devices.")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"><title>Miso /tools — MCP Helpers & IoT Scenes</title>
<style>
  body {{ margin:0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; background:#0f172a; color:#e2e8f0; }}
  header {{ padding:16px 24px; background:#1e293b; display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid #334155; }}
  nav a {{ color:#93c5fd; margin-left:16px; text-decoration:none; }}
  .wrap {{ max-width:900px; margin:24px auto; padding:0 16px; display:grid; gap:16px; }}
  .card {{ background:#1e293b; border:1px solid #334155; border-radius:12px; padding:16px; }}
  button {{ background:#4f46e5; color:#fff; border:none; border-radius:8px; padding:8px 14px; cursor:pointer; margin-right:8px; }}
  button:hover {{ background:#4338ca; }}
  pre {{ background:#0f172a; padding:10px; border-radius:8px; font-size:12px; overflow:auto; }}
</style>
</head>
<body>
<header>
  <div><b>Miso Tools & IoT</b> (<code>/tools</code>)</div>
  <nav><a href="/flow">/flow</a><a href="/tools">/tools</a><a href="/setup">/setup</a><a href="/">3D Stage</a></nav>
</header>
<div class="wrap">
  <div class="card">
    <h3>IoT Safety Gate & Smart-Home Scenes</h3>
    <p id="disclaimer-txt"></p>
    <button onclick="act('accept_iot', {{accepted:true}})">Accept IoT Notice</button>
    <button onclick="act('activate_scene', {{scene:'study'}})">Scene: Study</button>
    <button onclick="act('activate_scene', {{scene:'cozy'}})">Scene: Cozy</button>
    <button onclick="act('activate_scene', {{scene:'sleep'}})">Scene: Sleep</button>
  </div>
  <div class="card">
    <h3>MCP Helper Agents (Hermes / nanoMuse)</h3>
    <button onclick="act('toggle_mcp', {{enabled:true}})">Enable MCP Layer</button>
    <button onclick="act('toggle_mcp', {{enabled:false}})">Disable MCP Layer</button>
    <pre id="status-pre">Loading...</pre>
  </div>
</div>
<script>
document.getElementById('disclaimer-txt').textContent = {safe_disc};
async function load() {{
  const d = await fetch('/api/tools_status').then(r => r.json());
  document.getElementById('status-pre').textContent = JSON.stringify(d, null, 2);
}}
async function act(action, payload) {{
  const res = await fetch('/api/tools_action', {{
    method:'POST', headers:{{'Content-Type':'application/json'}},
    body: JSON.stringify({{action, ...payload}})
  }}).then(r => r.json());
  alert(JSON.stringify(res));
  load();
}}
load();
</script>
</body></html>"""


def render_setup_html() -> str:
    return """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"><title>Miso /setup — Configuration & Memory Ops</title>
<style>
  body { margin:0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; background:#0f172a; color:#e2e8f0; }
  header { padding:16px 24px; background:#1e293b; display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid #334155; }
  nav a { color:#93c5fd; margin-left:16px; text-decoration:none; }
  .wrap { max-width:900px; margin:24px auto; padding:0 16px; display:grid; gap:16px; }
  .card { background:#1e293b; border:1px solid #334155; border-radius:12px; padding:16px; }
  button { background:#0284c7; color:#fff; border:none; border-radius:8px; padding:8px 14px; cursor:pointer; margin-right:8px; }
  button.danger { background:#dc2626; }
  pre { background:#0f172a; padding:10px; border-radius:8px; font-size:12px; overflow:auto; }
</style>
</head>
<body>
<header>
  <div><b>Miso Setup & Memory Control</b> (<code>/setup</code>)</div>
  <nav><a href="/flow">/flow</a><a href="/tools">/tools</a><a href="/setup">/setup</a><a href="/">3D Stage</a></nav>
</header>
<div class="wrap">
  <div class="card">
    <h3>Memory Consolidation & Safe Wipe</h3>
    <button onclick="consolidate()">Consolidate Memories (10min)</button>
    <button class="danger" onclick="wipeMemory()">Backup & Wipe Memory</button>
    <pre id="op-out">Ready.</pre>
  </div>
  <div class="card">
    <h3>Pre-Flight Check</h3>
    <pre id="pf-out">Loading...</pre>
  </div>
</div>
<script>
async function consolidate() {
  const r = await fetch('/api/consolidate', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({level:'10min'})}).then(x => x.json());
  document.getElementById('op-out').textContent = JSON.stringify(r, null, 2);
}
async function wipeMemory() {
  if (!confirm('Back up memory_f, episodes.json, and chat_history.json then wipe active memory?')) return;
  const r = await fetch('/api/clear_memory', {method:'POST'}).then(x => x.json());
  document.getElementById('op-out').textContent = JSON.stringify(r, null, 2);
}
fetch('/api/preflight').then(r => r.json()).then(d => {
  document.getElementById('pf-out').textContent = JSON.stringify(d, null, 2);
});
</script>
</body></html>"""
