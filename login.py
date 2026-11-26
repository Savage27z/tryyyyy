"""Run once: logs in to your Telegram account and saves SESSION_STRING to .env.

The session string is written straight into .env and never shown on screen:
anyone holding it controls your account.
"""

import os
from pathlib import Path

from dotenv import load_dotenv, set_key
from telethon.sessions import StringSession
from telethon.sync import TelegramClient

ENV = Path(__file__).with_name(".env")
load_dotenv(ENV)
api_id = int(os.environ.get("API_ID") or input("API_ID: "))
api_hash = os.environ.get("API_HASH") or input("API_HASH: ")

with TelegramClient(StringSession(), api_id, api_hash) as client:
    me = client.get_me()
    session = client.session.save()

if not ENV.exists():
    ENV.write_text("")
set_key(str(ENV), "SESSION_STRING", session, quote_mode="never")
allowed = os.environ.get("ALLOWED_USERS", "").strip()
if str(me.id) not in allowed.replace(" ", "").split(","):
    set_key(str(ENV), "ALLOWED_USERS", f"{allowed},{me.id}" if allowed else str(me.id),
            quote_mode="never")

print(f"\nLogged in as {me.first_name} (id {me.id}).")
print(f"Saved SESSION_STRING and ALLOWED_USERS to {ENV.name}. Keep that file private.")
