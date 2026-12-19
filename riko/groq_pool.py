"""Thread-safe Groq API key pool with instant silent rotation on rate/quota limits."""
from __future__ import annotations

import os
import re
import threading
import time
from typing import Callable, TypeVar

from openai import OpenAI

T = TypeVar("T")

GROQ_BASE_URL = "https://api.groq.com/openai/v1"

_lock = threading.Lock()
_current_idx = 0
_cooldowns: dict[str, float] = {}


def get_keys() -> list[str]:
    """Collect all configured Groq API keys from env (GROQ_API_KEYS, GROQ_API_KEY, GROQ_API_KEY_1..20)."""
    candidates: list[str] = []

    raw_multi = os.getenv("GROQ_API_KEYS", "")
    if raw_multi:
        for part in re.split(r"[,;\s]+", raw_multi.strip()):
            if part:
                candidates.append(part)

    primary = os.getenv("GROQ_API_KEY", "").strip()
    if primary:
        candidates.append(primary)

    for i in range(1, 21):
        k = os.getenv(f"GROQ_API_KEY_{i}", "").strip()
        if k:
            candidates.append(k)

    # Preserve order while deduplicating and filtering obvious placeholders
    seen: set[str] = set()
    keys: list[str] = []
    for k in candidates:
        if k in seen or k.startswith("your_") or len(k) < 10:
            continue
        seen.add(k)
        keys.append(k)
    return keys


def has_groq_key() -> bool:
    """Return True if at least one Groq API key is configured."""
    return bool(get_keys())


def is_rate_limit_error(err: Exception) -> bool:
    """Detect Groq 429 / rate-limit / quota / invalid-key errors that warrant immediate rotation."""
    status = getattr(err, "status_code", None)
    if status in (429, 401, 403, 413):
        return True
    msg = str(err).lower()
    needles = (
        "429",
        "rate limit",
        "rate_limit",
        "tokens per minute",
        "requests per minute",
        "tokens per day",
        "requests per day",
        "limit reached",
        "quota",
        "too many requests",
        "exceeded",
        "invalid_api_key",
    )
    return any(n in msg for n in needles)


def _extract_cooldown(err: Exception) -> float:
    """Estimate cooldown seconds from Groq error text (defaults to 65s for RPM/TPM, 3600s for daily)."""
    msg = str(err).lower()
    if "per day" in msg or "tpd" in msg or "rpd" in msg or "invalid_api_key" in msg:
        return 3600.0
    m = re.search(r"try again in\s+(\d+(?:\.\d+)?)\s*(ms|s|m|h)", msg)
    if m:
        val = float(m.group(1))
        unit = m.group(2)
        if unit == "ms":
            return max(2.0, val / 1000.0 + 1.0)
        if unit == "s":
            return max(5.0, val + 2.0)
        if unit == "m":
            return max(30.0, val * 60.0 + 2.0)
        if unit == "h":
            return max(60.0, val * 3600.0)
    return 65.0


def get_active_key() -> str | None:
    """Return the current healthy Groq key, or the soonest-expiring key if all are cooling down."""
    global _current_idx
    keys = get_keys()
    if not keys:
        return None
    now = time.time()
    with _lock:
        n = len(keys)
        start = _current_idx % n
        for offset in range(n):
            idx = (start + offset) % n
            key = keys[idx]
            if _cooldowns.get(key, 0.0) <= now:
                _current_idx = idx
                return key
        # All keys are cooling down; pick the one whose cooldown expires earliest
        best_idx = min(range(n), key=lambda i: _cooldowns.get(keys[i], 0.0))
        _current_idx = best_idx
        return keys[best_idx]


def mark_rate_limited(key: str, cooldown_sec: float = 65.0) -> str | None:
    """Put a key on cooldown and immediately advance to the next available key silently."""
    global _current_idx
    keys = get_keys()
    if not keys:
        return None
    now = time.time()
    with _lock:
        _cooldowns[key] = now + max(1.0, float(cooldown_sec))
        n = len(keys)
        if key in keys:
            _current_idx = (keys.index(key) + 1) % n
        else:
            _current_idx = (_current_idx + 1) % n
        for offset in range(n):
            idx = (_current_idx + offset) % n
            if _cooldowns.get(keys[idx], 0.0) <= now:
                _current_idx = idx
                return keys[idx]
        return keys[_current_idx]


def reset_state() -> None:
    """Reset rotation pointer and cooldowns (for tests)."""
    global _current_idx
    with _lock:
        _current_idx = 0
        _cooldowns.clear()


def get_groq_client(key: str | None = None, **client_kwargs) -> OpenAI:
    """Create an OpenAI client pointed at Groq using the active (or specified) key."""
    api_key = key or get_active_key()
    return OpenAI(api_key=api_key, base_url=GROQ_BASE_URL, **client_kwargs)


def call_with_rotation(fn: Callable[[OpenAI], T], **client_kwargs) -> T:
    """Execute `fn(client)` with automatic silent key rotation on rate-limit/quota errors."""
    keys = get_keys()
    if not keys:
        raise RuntimeError("No GROQ_API_KEY / GROQ_API_KEYS configured.")

    last_err: Exception | None = None
    tried: set[str] = set()
    max_attempts = len(keys)

    for _ in range(max_attempts):
        key = get_active_key()
        if not key:
            break
        if key in tried and len(tried) >= len(keys):
            break
        tried.add(key)
        client = get_groq_client(key=key, **client_kwargs)
        try:
            return fn(client)
        except Exception as err:
            last_err = err
            if is_rate_limit_error(err) and len(keys) > 1:
                mark_rate_limited(key, _extract_cooldown(err))
                continue
            raise

    if last_err is not None:
        raise last_err
    raise RuntimeError("All Groq API keys exhausted.")
