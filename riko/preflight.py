"""Pre-flight validator, PID instance tracking, & support diagnostics (inspired by OpenAmika's launch.py)."""
from __future__ import annotations

import datetime
import json
import os
import platform
import socket
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any

from riko.config import ROOT


def _logs_dir() -> Path:
    d = ROOT / "logs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def kill_stale_instance(name: str = "miso"):
    """Terminates any leftover previous instance PID and cleans stale generated audio files."""
    inst_path = _logs_dir() / "instance.json"
    if inst_path.exists():
        try:
            data = json.loads(inst_path.read_text(encoding="utf-8"))
            prev = data.get(name, {})
            pid = prev.get("pid")
            if isinstance(pid, int) and pid > 0 and pid != os.getpid():
                if sys.platform == "win32":
                    subprocess.run(
                        ["taskkill", "/pid", str(pid), "/T", "/F"],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=5,
                    )
                else:
                    import signal
                    try:
                        os.kill(pid, signal.SIGTERM)
                    except ProcessLookupError:
                        pass
        except Exception:
            pass

    audio_dir = ROOT / "client" / "audio"
    if audio_dir.is_dir():
        for pattern in ("chunk_*.wav", "stream_*.wav", "output.wav", "warmup.wav"):
            for wav in audio_dir.glob(pattern):
                try:
                    wav.unlink()
                except Exception:
                    pass


def record_instance_pid(name: str = "miso"):
    """Writes current PID + executable to logs/instance.json for safe shutdown."""
    inst_path = _logs_dir() / "instance.json"
    data = {}
    if inst_path.exists():
        try:
            data = json.loads(inst_path.read_text(encoding="utf-8"))
        except Exception:
            data = {}
    data[name] = {
        "pid": os.getpid(),
        "exe": sys.executable,
        "started_at": datetime.datetime.now().isoformat(timespec="seconds"),
    }
    inst_path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def is_port_free(port: int, host: str = "127.0.0.1") -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind((host, port))
            return True
        except OSError:
            return False


def get_windows_excluded_ports() -> list[tuple[int, int]]:
    """Checks Windows Hyper-V/WSL2/Docker reserved TCP port ranges."""
    if sys.platform != "win32":
        return []
    try:
        out = subprocess.check_output(
            ["netsh", "interface", "ipv4", "show", "excludedportrange", "protocol=tcp"],
            text=True,
            timeout=5,
            stderr=subprocess.DEVNULL,
        )
        ranges = []
        for line in out.splitlines():
            parts = line.strip().split()
            if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
                ranges.append((int(parts[0]), int(parts[1])))
        return ranges
    except Exception:
        return []


def run_preflight(cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """Runs OpenAmika-style pre-flight checks on ports, keys, files, and helpers."""
    if cfg is None:
        from riko.config import load_config
        cfg = load_config()

    checks = []

    # 1. VRM avatar check
    vrm_rel = cfg.get("vrm_model", "character_files/sample_avatar.vrm")
    vrm_ok = (ROOT / vrm_rel).exists()
    checks.append({"name": "vrm_avatar", "ok": vrm_ok, "detail": vrm_rel})

    # 2. LLM key / provider check
    from riko import groq_pool
    provider = (os.getenv("LLM_PROVIDER") or cfg.get("llm_provider") or "").strip().lower()
    has_llm = (
        provider == "ollama"
        or groq_pool.has_groq_key()
        or bool(os.getenv("OPENAI_API_KEY"))
        or bool(os.getenv("OPENROUTER_API_KEY"))
        or bool(os.getenv("DASHSCOPE_API_KEY"))
    )
    checks.append({"name": "llm_provider", "ok": has_llm, "detail": provider or "auto (groq/openai)"})

    # 3. TTS check (GPT-SoVITS)
    tts_mode = cfg.get("tts", "sovits")
    tts_ok = (tts_mode == "sovits")
    checks.append({"name": "tts_engine", "ok": tts_ok, "detail": tts_mode})

    # 4. Ports 8080 (HTTP) & 8081 (WebSocket)
    excluded = get_windows_excluded_ports()
    for port_label, p in [("http_8080", 8080), ("ws_8081", 8081)]:
        in_excluded = any(lo <= p <= hi for lo, hi in excluded)
        free = is_port_free(p)
        checks.append({
            "name": port_label,
            "ok": not in_excluded,
            "detail": f"port {p} {'free' if free else 'in_use'}{' (RESERVED!)' if in_excluded else ''}",
        })

    # 5. Memory store check
    checks.append({"name": "vector_memory", "ok": True, "detail": str(ROOT / "memory_f")})

    report = {
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
        "platform": platform.platform(),
        "python": sys.version.split()[0],
        "ready": all(c["ok"] for c in checks),
        "checks": checks,
    }
    try:
        (_logs_dir() / "preflight.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    except Exception:
        pass
    return report


def create_diagnose_bundle() -> str:
    """Packages preflight report, sanitized config, and recent logs into logs/diagnose_*.zip."""
    from riko.config import load_config
    cfg = load_config()
    report = run_preflight(cfg)
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    zip_path = _logs_dir() / f"diagnose_{ts}.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("preflight.json", json.dumps(report, indent=2))
        safe_cfg = {k: v for k, v in cfg.items() if "key" not in k.lower() and "token" not in k.lower()}
        zf.writestr("config_sanitized.json", json.dumps(safe_cfg, indent=2, default=str))
        for log_file in _logs_dir().glob("*.log"):
            lines = log_file.read_text(encoding="utf-8", errors="replace").splitlines()[-200:]
            zf.writestr(f"logs/{log_file.name}", "\n".join(lines))
    return str(zip_path)
