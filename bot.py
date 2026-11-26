"""
Private "save restricted content" bot.

Two clients run side by side:
  * user client  - logs in as your own Telegram account (via a session string).
                   It can open any post your account can see, including posts in
                   chats with "Restrict saving content" turned on, and download them.
  * bot client   - the bot you chat with. It receives links from you and sends
                   the downloaded files back.

Only Telegram user IDs listed in ALLOWED_USERS can use the bot.
"""

import asyncio
import logging
import os
import re
import shutil
import tempfile
import time
from pathlib import Path

from dotenv import load_dotenv
from telethon import TelegramClient, events, errors, functions
from telethon.sessions import StringSession
from telethon.tl.types import MessageMediaWebPage, PeerChannel

load_dotenv()

API_ID = int(os.environ["API_ID"])
API_HASH = os.environ["API_HASH"]
BOT_TOKEN = os.environ["BOT_TOKEN"]
SESSION_STRING = os.environ["SESSION_STRING"]
ALLOWED_USERS = {
    int(x) for x in os.environ.get("ALLOWED_USERS", "").replace(" ", "").split(",") if x
}
MAX_RANGE = int(os.environ.get("MAX_RANGE", "100"))
CAPTION_LIMIT = 1024

logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
log = logging.getLogger("saver")

# --- link parsing -----------------------------------------------------------

INVITE_RE = re.compile(r"(?:https?://)?(?:www\.)?t(?:elegram)?\.me/(?:\+|joinchat/)([\w-]+)")
POST_RE = re.compile(
    r"(?:https?://)?(?:www\.)?t(?:elegram)?\.me/"
    r"(?:c/(?P<cid>\d+)|(?P<user>[A-Za-z]\w{3,}))/"
    r"(?:(?P<thread>\d+)/)?"
    r"(?P<start>\d+)(?:-(?P<end>\d+))?"
)


def parse_invites(text: str) -> list[str]:
    return INVITE_RE.findall(text)


def parse_posts(text: str) -> list[tuple[int | str, int, int]]:
    """Return (peer, first_id, last_id) for each post link in text.

    peer is an int channel id for private /c/ links, or a username string.
    Supports ranges: t.me/c/123/10-25 fetches posts 10 through 25.
    """
    out = []
    for m in POST_RE.finditer(text):
        if m.group("user") in ("joinchat", "addstickers", "share"):
            continue
        peer = int(m.group("cid")) if m.group("cid") else m.group("user")
        start = int(m.group("start"))
        end = int(m.group("end") or start)
        if end < start:
            start, end = end, start
        out.append((peer, start, end))
    return out


# --- clients ----------------------------------------------------------------

user = TelegramClient(StringSession(SESSION_STRING), API_ID, API_HASH)
bot = TelegramClient("bot", API_ID, API_HASH)
locks: dict[int, asyncio.Lock] = {}

HELP = (
    "**Help:**\n\n"
    "**Public channel:** send me the post link.\n\n"
    "**Private channel:** send the invite link first (t.me/+...), then the post link.\n"
    "Private post links contain `/c/`.\n\n"
    "**Ranges:** `https://t.me/c/123456/10-25` fetches posts 10 to 25.\n\n"
    "Supports photos, videos, files, voice, audio, stickers and text."
)


def allowed(event) -> bool:
    return event.sender_id in ALLOWED_USERS


class Progress:
    """Edits a status message with download/upload progress, at most every 3s."""

    def __init__(self, status, label):
        self.status, self.label, self.last = status, label, 0.0

    async def __call__(self, current, total):
        now = time.monotonic()
        if now - self.last < 3 or not total:
            return
        self.last = now
        pct = current * 100 / total
        try:
            await self.status.edit(
                f"{self.label} {pct:.0f}%  ({current / 1e6:.1f} / {total / 1e6:.1f} MB)"
            )
        except errors.MessageNotModifiedError:
            pass
        except errors.FloodWaitError:
            pass


async def resolve(peer):
    target = PeerChannel(peer) if isinstance(peer, int) else peer
    try:
        return await user.get_entity(target)
    except ValueError:
        # Not in the session's cache yet: load dialogs once and retry.
        await user.get_dialogs()
        return await user.get_entity(target)


async def fetch(entity, start, end):
    msgs = await user.get_messages(entity, ids=list(range(start, end + 1)))
    msgs = [m for m in msgs if m]
    # A single link to one photo of an album: pull in the whole album.
    if start == end and msgs and msgs[0].grouped_id:
        gid = msgs[0].grouped_id
        around = await user.get_messages(
            entity, ids=list(range(max(1, start - 10), start + 11))
        )
        msgs = [m for m in around if m and m.grouped_id == gid]
    return msgs


async def send_text(chat, msg):
    if not msg.text:
        return
    try:
        await bot.send_message(chat, msg.message, formatting_entities=msg.entities)
    except errors.RPCError:
        await bot.send_message(chat, msg.message, parse_mode=None)


async def send_one(chat, msg, workdir: Path, status):
    if not msg.media or isinstance(msg.media, MessageMediaWebPage):
        await send_text(chat, msg)
        return

    path = await download(msg, workdir, status)
    if not path:
        await send_text(chat, msg)
        return

    caption = msg.message or ""
    long_caption = len(caption) > CAPTION_LIMIT
    kwargs = {
        "caption": caption[:CAPTION_LIMIT] if not long_caption else "",
        "formatting_entities": msg.entities if not long_caption else None,
        "progress_callback": Progress(status, "⬆️ Uploading"),
    }
    if msg.document:
        # Keep original filename, duration, resolution, voice/round flags, etc.
        kwargs["attributes"] = msg.document.attributes
        kwargs["supports_streaming"] = True
        kwargs["voice_note"] = bool(msg.voice)
        kwargs["video_note"] = bool(msg.video_note)

    try:
        await bot.send_file(chat, path, **kwargs)
    except errors.RPCError:
        # Formatting or attribute mismatch: retry plain.
        await bot.send_file(chat, path, caption=caption[:CAPTION_LIMIT], parse_mode=None)
    finally:
        Path(path).unlink(missing_ok=True)

    if long_caption:
        await send_text(chat, msg)


async def download(msg, workdir: Path, status):
    return await user.download_media(
        msg, file=str(workdir), progress_callback=Progress(status, "⬇️ Downloading")
    )


def is_album_media(msg) -> bool:
    return bool(msg.grouped_id and (msg.photo or msg.video or msg.document or msg.audio))


async def send_album(chat, msgs, workdir: Path, status):
    """Send messages that share a grouped_id as one album (up to 10 items)."""
    paths, captions = [], []
    try:
        for m in msgs:
            p = await download(m, workdir, status)
            if p:
                paths.append(p)
                captions.append((m.message or "")[:CAPTION_LIMIT])
        if not paths:
            return
        await status.edit(f"⬆️ Uploading album ({len(paths)} items)…")
        try:
            await bot.send_file(chat, paths, caption=captions, supports_streaming=True)
        except errors.RPCError:
            # Mixed media types can't share an album: fall back to one by one.
            for m in msgs:
                await send_one(chat, m, workdir, status)
    finally:
        for p in paths:
            Path(p).unlink(missing_ok=True)


def batches(msgs):
    """Group consecutive album items together; everything else goes alone."""
    out = []
    for m in msgs:
        if (
            out
            and is_album_media(m)
            and is_album_media(out[-1][0])
            and out[-1][0].grouped_id == m.grouped_id
            and len(out[-1]) < 10
        ):
            out[-1].append(m)
        else:
            out.append([m])
    return out


# --- handlers ---------------------------------------------------------------

@bot.on(events.NewMessage(pattern=r"^/(start|help)"))
async def on_start(event):
    if not allowed(event):
        await event.reply(f"This bot is private. Your ID: `{event.sender_id}`")
        return
    await event.reply(HELP)


@bot.on(events.NewMessage(func=lambda e: e.is_private and not e.raw_text.startswith("/")))
async def on_message(event):
    if not allowed(event):
        return

    text = event.raw_text
    invites, posts = parse_invites(text), parse_posts(text)
    if not invites and not posts:
        await event.reply("Send me a post link or an invite link. /help")
        return

    lock = locks.setdefault(event.sender_id, asyncio.Lock())
    async with lock:
        for h in invites:
            await join(event, h)
        for peer, start, end in posts:
            await handle_post(event, peer, start, end)


async def join(event, invite_hash):
    try:
        await user(functions.messages.ImportChatInviteRequest(invite_hash))
        await event.reply("✅ Joined. Now send the post link.")
    except errors.UserAlreadyParticipantError:
        await event.reply("✅ Already a member. Send the post link.")
    except errors.InviteRequestSentError:
        await event.reply("⏳ Join request sent. An admin has to approve it first.")
    except (errors.InviteHashExpiredError, errors.InviteHashInvalidError):
        await event.reply("❌ That invite link is invalid or expired.")
    except errors.FloodWaitError as e:
        await event.reply(f"⏳ Telegram rate limit, try again in {e.seconds}s.")


async def handle_post(event, peer, start, end):
    if end - start + 1 > MAX_RANGE:
        await event.reply(f"❌ Range too large (max {MAX_RANGE} posts).")
        return

    status = await event.reply("🔎 Fetching…")
    workdir = Path(tempfile.mkdtemp(prefix="saver_"))
    sent = 0
    try:
        try:
            entity = await resolve(peer)
        except (ValueError, errors.RPCError):
            hint = " Send the invite link first." if isinstance(peer, int) else ""
            await status.edit(f"❌ Can't open that chat.{hint}")
            return

        msgs = await fetch(entity, start, end)
        if not msgs:
            await status.edit("❌ Post not found (deleted, or wrong link).")
            return

        groups = batches(msgs)
        for i, group in enumerate(groups, 1):
            msg = group[0]
            if len(groups) > 1:
                await status.edit(f"📦 {i}/{len(groups)}")
            while True:
                try:
                    if len(group) > 1:
                        await send_album(event.chat_id, group, workdir, status)
                    else:
                        await send_one(event.chat_id, msg, workdir, status)
                    sent += len(group)
                    break
                except errors.FloodWaitError as e:
                    await status.edit(f"⏳ Rate limited, waiting {e.seconds}s…")
                    await asyncio.sleep(e.seconds + 1)
                except Exception as e:  # keep going with the rest of a range
                    log.exception("failed on %s/%s", peer, msg.id)
                    await event.reply(f"⚠️ Post {msg.id} failed: {type(e).__name__}")
                    break
        await status.delete()
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
        log.info("user %s: %s/%s-%s, sent %d", event.sender_id, peer, start, end, sent)


async def main():
    if not SESSION_STRING:
        raise SystemExit("Set SESSION_STRING in .env (run login.py first).")
    if not ALLOWED_USERS:
        raise SystemExit("Set ALLOWED_USERS in .env to your Telegram user ID.")
    await user.connect()
    if not await user.is_user_authorized():
        raise SystemExit("SESSION_STRING is invalid or expired. Run login.py again.")
    await bot.start(bot_token=BOT_TOKEN)
    me, b = await user.get_me(), await bot.get_me()
    log.info("user client: %s (%s) | bot: @%s", me.first_name, me.id, b.username)
    await bot.run_until_disconnected()


if __name__ == "__main__":
    asyncio.run(main())
