"""Unified Multi-Channel Messenger Bridge: Telegram + Discord (inspired by OpenAmika's messengers/)."""
from __future__ import annotations

import json
import os
import threading
import time

import requests

from riko import llm, tags, telegram_bot


def start_messengers(cfg: dict):
    """Starts Telegram and (if configured) Discord messenger bridges."""
    telegram_bot.start_telegram_bridge(cfg)
    discord_token = os.getenv("DISCORD_BOT_TOKEN", "").strip()
    if discord_token:
        threading.Thread(target=_discord_gateway_loop, args=(discord_token, cfg), daemon=True).start()


def _is_discord_user_allowed(author_id: str) -> bool:
    allowed = os.getenv("DISCORD_ALLOWED_USER_IDS", "").strip()
    if not allowed:
        return True
    allow_set = {x.strip() for x in allowed.split(",") if x.strip()}
    return str(author_id) in allow_set


def _discord_gateway_loop(token: str, cfg: dict):
    """Lightweight Discord Gateway v10 WebSocket listener using built-in websockets + requests."""
    import asyncio
    import websockets

    async def _run():
        gw_url = "wss://gateway.discord.gg/?v=10&encoding=json"
        headers = {"Authorization": f"Bot {token}", "Content-Type": "application/json"}
        while True:
            try:
                async with websockets.connect(gw_url, max_size=4 * 1024 * 1024) as ws:
                    hello = json.loads(await ws.recv())
                    hb_interval = hello.get("d", {}).get("heartbeat_interval", 41250) / 1000.0

                    # Identify with GuildMessages + DirectMessages + MessageContent intents
                    await ws.send(json.dumps({
                        "op": 2,
                        "d": {
                            "token": token,
                            "intents": (1 << 9) | (1 << 12) | (1 << 15),
                            "properties": {"os": "windows", "browser": "miso", "device": "miso"},
                        },
                    }))
                    print("[discord] Connected to Discord Gateway v10!")

                    async def _heartbeat():
                        while True:
                            await asyncio.sleep(hb_interval)
                            await ws.send(json.dumps({"op": 1, "d": None}))

                    hb_task = asyncio.create_task(_heartbeat())
                    try:
                        async for raw in ws:
                            pkt = json.loads(raw)
                            if pkt.get("t") == "MESSAGE_CREATE":
                                d = pkt.get("d", {})
                                author = d.get("author", {})
                                if author.get("bot"):
                                    continue
                                if not _is_discord_user_allowed(author.get("id", "")):
                                    continue
                                content = (d.get("content") or "").strip()
                                channel_id = d.get("channel_id")
                                if not content or not channel_id:
                                    continue
                                raw_reply = await asyncio.to_thread(llm.reply, f"[Channel: Discord] {content}", cfg)
                                clean_reply = tags.parse_reply_tags(raw_reply).clean_text
                                requests.post(
                                    f"https://discord.com/api/v10/channels/{channel_id}/messages",
                                    headers=headers,
                                    json={"content": clean_reply[:1900]},
                                    timeout=10,
                                )
                    finally:
                        hb_task.cancel()
            except Exception as e:
                print(f"[discord reconnect] {e}")
                await asyncio.sleep(5)

    asyncio.run(_run())
