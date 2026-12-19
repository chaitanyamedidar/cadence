"""Link the family's Telegram chat to the bot, once.

1. In Telegram, open @BotFather, send /newbot, and put the token in .env as TELEGRAM_BOT_TOKEN.
2. From the family member's phone (or a family group the bot was added to), send the bot any message.
3. Run:   uv run python scripts/telegram_link.py
It saves the chat in data/telegram.json and sends one test message there.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import notify  # noqa: E402

token, _ = notify.settings()
if not token:
    sys.exit("TELEGRAM_BOT_TOKEN is not set in .env.")
try:
    r = httpx.get(f"{notify.API}/bot{token}/getUpdates", timeout=10)
except httpx.HTTPError:
    sys.exit("Could not reach Telegram.")          # no exception text: it would contain the token
if r.status_code != 200:
    sys.exit(f"Telegram refused the token (HTTP {r.status_code}). Check TELEGRAM_BOT_TOKEN.")
chats = {}
for u in r.json().get("result", []):
    chat = (u.get("message") or u.get("channel_post") or u.get("my_chat_member") or {}).get("chat")
    if chat:
        chats[chat["id"]] = chat.get("type", "?")
if not chats:
    sys.exit("No chat found yet. Send the bot a message from the family's Telegram, then run this again.")
if len(chats) > 1 and len(sys.argv) < 2:
    print("More than one chat has written to the bot. Run again with the one to use:")
    for cid, kind in chats.items():
        print(f"  uv run python scripts/telegram_link.py {cid}    ({kind} chat)")
    sys.exit(1)
chat_id = int(sys.argv[1]) if len(sys.argv) > 1 else next(iter(chats))
if chat_id not in chats:
    sys.exit("That chat has not written to the bot.")
notify.chat_file().parent.mkdir(parents=True, exist_ok=True)
notify.chat_file().write_text(json.dumps({"chat_id": chat_id}), encoding="utf-8")
print("Linked a", chats[chat_id], "chat. Test message:",
      notify.post(token, str(chat_id), "Daily check-in alerts are linked to this chat. You will get a message here only when one of the doctor's rules is triggered."))
