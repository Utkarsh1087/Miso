"""MCP (Model Context Protocol) Client, Helper Agent Bridge & Post-Speech Clerk (inspired by OpenAmika)."""
from __future__ import annotations

import json
import os
import threading
import time
import uuid
from pathlib import Path
from typing import Any

import requests

from riko.config import ROOT

_jobs_lock = threading.RLock()
_active_jobs: dict[str, dict[str, Any]] = {}


def _tools_config_path() -> Path:
    return ROOT / "config" / "tools.json"


def load_tools_config() -> dict[str, Any]:
    p = _tools_config_path()
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            pass
    ex = ROOT / "config" / "tools.example.json"
    if ex.exists():
        try:
            return json.loads(ex.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"enabled": False, "mcpServers": {}}


def save_tools_config(cfg: dict[str, Any]) -> bool:
    p = _tools_config_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    return True


def probe_server_health(name: str, server_cfg: dict[str, Any]) -> dict[str, Any]:
    """Checks whether an HTTP MCP/helper server is reachable."""
    if not server_cfg.get("enabled", False):
        return {"name": name, "ok": False, "reason": "disabled"}
    url = (server_cfg.get("url") or "").rstrip("/")
    if not url:
        return {"name": name, "ok": True, "reason": "stdio_configured"}
    try:
        resp = requests.get(f"{url}/health", timeout=2.0)
        return {"name": name, "ok": resp.ok, "status_code": resp.status_code}
    except Exception as e:
        return {"name": name, "ok": False, "reason": str(e)}


def list_helper_status() -> dict[str, Any]:
    cfg = load_tools_config()
    enabled = bool(cfg.get("enabled", False))
    servers = cfg.get("mcpServers", {})
    health = [probe_server_health(k, v) for k, v in servers.items()] if enabled else []
    with _jobs_lock:
        jobs = list(_active_jobs.values())
    return {
        "enabled": enabled,
        "servers": health,
        "jobs": jobs,
        "any_running": any(j.get("state") in ("queued", "running", "waiting_approval") for j in jobs),
    }


def dispatch_helper_ask(server_name: str, task: str, quoted_user_words: str = "") -> dict[str, Any]:
    """Starts an async helper job (ask/status/answer/stop contract)."""
    cfg = load_tools_config()
    if not cfg.get("enabled", False):
        return {"error": "MCP tools layer is disabled in config/tools.json."}
    srv = cfg.get("mcpServers", {}).get(server_name)
    if not srv or not srv.get("enabled", False):
        return {"error": f"Helper '{server_name}' is not enabled."}

    job_id = str(uuid.uuid4())[:8]
    job = {
        "job": job_id,
        "server": server_name,
        "task": task,
        "quoted_words": quoted_user_words,
        "state": "queued",
        "events": ["sent"],
        "result": None,
        "error": None,
        "started_at": time.time(),
    }
    with _jobs_lock:
        _active_jobs[job_id] = job

    url = (srv.get("url") or "").rstrip("/")
    api_key = os.getenv(srv.get("api_key_env", ""), "")
    if not url:
        with _jobs_lock:
            job["state"] = "error"
            job["error"] = "No HTTP URL configured for helper."
        return job

    def _run():
        with _jobs_lock:
            job["state"] = "running"
            job["events"].append("started")
        try:
            headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
            resp = requests.post(
                f"{url}/v1/runs",
                json={"task": task, "context": quoted_user_words},
                headers=headers,
                timeout=30,
            )
            if resp.ok:
                with _jobs_lock:
                    job["state"] = "completed"
                    job["result"] = resp.json()
                    job["events"].append("completed")
            else:
                with _jobs_lock:
                    job["state"] = "error"
                    job["error"] = f"HTTP {resp.status_code}"
        except Exception as e:
            with _jobs_lock:
                job["state"] = "error"
                job["error"] = str(e)

    threading.Thread(target=_run, daemon=True).start()
    return job


def stop_helper_job(job_id: str) -> bool:
    with _jobs_lock:
        job = _active_jobs.get(job_id)
        if not job:
            return False
        job["state"] = "stopped"
        job["events"].append("stopped")
        return True
