"""Unit tests for riko.groq_pool silent API key rotation."""
from __future__ import annotations

from riko import groq_pool


def _clear_groq_env(monkeypatch):
    for k in ["GROQ_API_KEY", "GROQ_API_KEYS"] + [f"GROQ_API_KEY_{i}" for i in range(1, 21)]:
        monkeypatch.delenv(k, raising=False)
    groq_pool.reset_state()


def test_get_keys_collects_and_deduplicates(monkeypatch):
    _clear_groq_env(monkeypatch)
    monkeypatch.setenv("GROQ_API_KEY", "gsk_primary_1111111111")
    monkeypatch.setenv("GROQ_API_KEYS", "gsk_multi_a_22222222, gsk_primary_1111111111, gsk_multi_b_33333333")
    monkeypatch.setenv("GROQ_API_KEY_2", "gsk_numbered_44444444")

    keys = groq_pool.get_keys()
    assert keys == [
        "gsk_multi_a_22222222",
        "gsk_primary_1111111111",
        "gsk_multi_b_33333333",
        "gsk_numbered_44444444",
    ]


def test_call_with_rotation_switches_silently_on_rate_limit(monkeypatch):
    _clear_groq_env(monkeypatch)
    monkeypatch.setenv("GROQ_API_KEYS", "gsk_key_one_11111111,gsk_key_two_22222222,gsk_key_three_3333333")

    seen_keys = []

    class FakeClient:
        def __init__(self, api_key, **_):
            self.api_key = api_key

    monkeypatch.setattr(groq_pool, "OpenAI", FakeClient)

    def worker(client):
        seen_keys.append(client.api_key)
        if client.api_key == "gsk_key_one_11111111":
            raise RuntimeError("Error code: 429 - rate_limit_exceeded: Tokens per minute limit reached")
        return "ok-from-" + client.api_key

    result = groq_pool.call_with_rotation(worker)
    assert result == "ok-from-gsk_key_two_22222222"
    assert seen_keys == ["gsk_key_one_11111111", "gsk_key_two_22222222"]
    # Subsequent call stays on the healthy second key immediately
    assert groq_pool.get_active_key() == "gsk_key_two_22222222"


def test_non_rate_limit_error_is_not_swallowed(monkeypatch):
    _clear_groq_env(monkeypatch)
    monkeypatch.setenv("GROQ_API_KEYS", "gsk_key_one_11111111,gsk_key_two_22222222")

    class FakeClient:
        def __init__(self, api_key, **_):
            self.api_key = api_key

    monkeypatch.setattr(groq_pool, "OpenAI", FakeClient)

    def worker(_client):
        raise ValueError("bad prompt payload")

    try:
        groq_pool.call_with_rotation(worker)
        assert False, "Expected ValueError"
    except ValueError as e:
        assert "bad prompt payload" in str(e)
