"""Run once: logs in to your Telegram account and prints a SESSION_STRING for .env.

Treat the printed string like a password: anyone holding it controls your account.
"""

import os

from dotenv import load_dotenv
from telethon.sessions import StringSession
from telethon.sync import TelegramClient

load_dotenv()
api_id = int(os.environ.get("API_ID") or input("API_ID: "))
api_hash = os.environ.get("API_HASH") or input("API_HASH: ")

with TelegramClient(StringSession(), api_id, api_hash) as client:
    me = client.get_me()
    print(f"\nLogged in as {me.first_name} (id {me.id}).")
    print("Put this in .env as SESSION_STRING (keep it secret):\n")
    print(client.session.save())
    print(f"\nYour user ID for ALLOWED_USERS: {me.id}")
