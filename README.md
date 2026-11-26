# tg-saver

Private Telegram bot that saves posts from chats with "Restrict saving content" on,
for chats your own account is a member of. Only users in `ALLOWED_USERS` can use it.

## Setup

**Windows, easiest:** double-click `setup.bat`. It installs Python if needed, creates the venv,
runs the tests, opens `.env` in Notepad for your keys, logs you in (saving SESSION_STRING
and ALLOWED_USERS into `.env` itself) and starts the bot. Afterwards use `run.bat`.

**Manual:**

1. Get `API_ID` / `API_HASH` at https://my.telegram.org (API development tools).
2. Create a bot with @BotFather, copy the token.
3. Install:
   ```
   python -m venv .venv
   .venv/bin/pip install -r requirements.txt      # Windows: .venv\Scripts\pip
   ```
4. `cp .env.example .env`, fill in API_ID, API_HASH, BOT_TOKEN.
5. `.venv/bin/python login.py` — log in with your phone number and code. It saves
   SESSION_STRING and your user ID (ALLOWED_USERS) into `.env` for you.
6. `.venv/bin/python bot.py`

## Use

- Public channel: send the post link, e.g. `https://t.me/channel/123`
- Private channel: send the invite link (`https://t.me/+...`) once, then post links (`https://t.me/c/.../123`)
- Ranges: `https://t.me/c/123456/10-25`
- Albums: a link to any item in an album sends the whole album.

## Notes

- `SESSION_STRING` gives full access to your account. Never share or commit `.env`.
- Upload limit is 2 GB per file (the bot uploads over MTProto, not the 50 MB Bot API).
- Using a userbot is against the spirit of Telegram's ToS; keep it to your own content
  and low volume. Heavy use can get the account rate-limited or banned.
