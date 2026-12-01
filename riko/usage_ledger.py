"""Usage Ledger & Cost Settlement (inspired by OpenAmika's f_usage / f_settle).
Tracks prompt/completion/cached tokens, latency, and estimated USD cost per turn.
"""
from __future__ import annotations

import datetime
import json
import threading
from pathlib import Path
from typing import Any

from riko.config import ROOT

_lock = threading.RLock()


def _ledger_path() -> Path:
    return ROOT / "usage_ledger.json"


def _pricing_path() -> Path:
    from riko.config import ROOT as CONFIG_ROOT
    return CONFIG_ROOT / "config" / "pricing.json"


def load_pricing() -> dict[str, dict[str, float]]:
    p = _pricing_path()
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8")).get("models", {})
    except Exception:
        return {}


def estimate_cost_usd(
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
    cached_tokens: int = 0,
    provider: str = "",
) -> float:
    if provider == "ollama" or model.startswith("ollama/"):
        return 0.0
    pricing = load_pricing()
    rates = pricing.get(model)
    if not rates:
        return 0.0
    uncached_prompt = max(0, prompt_tokens - cached_tokens)
    cost = (
        (uncached_prompt / 1_000_000.0) * rates.get("input_per_1m", 0.0)
        + (cached_tokens / 1_000_000.0) * rates.get("cached_input_per_1m", 0.0)
        + (completion_tokens / 1_000_000.0) * rates.get("output_per_1m", 0.0)
    )
    return round(cost, 6)


def record_usage(
    provider: str,
    model: str,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    cached_tokens: int = 0,
    latency_ms: float = 0.0,
    role: str = "deep",
) -> dict[str, Any]:
    """Appends a usage record and updates aggregate totals."""
    cost = estimate_cost_usd(model, prompt_tokens, completion_tokens, cached_tokens, provider=provider)
    entry = {
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
        "provider": provider,
        "model": model,
        "role": role,
        "prompt_tokens": int(prompt_tokens),
        "completion_tokens": int(completion_tokens),
        "cached_tokens": int(cached_tokens),
        "latency_ms": round(float(latency_ms), 1),
        "cost_usd": cost,
    }
    with _lock:
        data = get_usage_summary()
        data["turns"].append(entry)
        # Keep last 200 turns in ledger file
        if len(data["turns"]) > 200:
            data["turns"] = data["turns"][-200:]
        totals = data["totals"]
        totals["turns_count"] += 1
        totals["prompt_tokens"] += entry["prompt_tokens"]
        totals["completion_tokens"] += entry["completion_tokens"]
        totals["cached_tokens"] += entry["cached_tokens"]
        totals["cost_usd"] = round(totals["cost_usd"] + cost, 6)
        try:
            with open(_ledger_path(), "w", encoding="utf-8") as f:
                f.write(json.dumps(data, indent=2))
        except Exception:
            pass
    return entry


def get_usage_summary() -> dict[str, Any]:
    with _lock:
        p = _ledger_path()
        if p.exists():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(data, dict) and "totals" in data:
                    return data
            except Exception:
                pass
        return {
            "totals": {
                "turns_count": 0,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "cached_tokens": 0,
                "cost_usd": 0.0,
            },
            "turns": [],
        }
