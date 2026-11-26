import os

for k, v in {"API_ID": "1", "API_HASH": "x", "BOT_TOKEN": "1:x", "SESSION_STRING": ""}.items():
    os.environ.setdefault(k, v)

from bot import parse_invites, parse_posts  # noqa: E402


def test_public_post():
    assert parse_posts("https://t.me/durov/123") == [("durov", 123, 123)]


def test_private_post():
    assert parse_posts("t.me/c/1234567890/55") == [(1234567890, 55, 55)]


def test_topic_post():
    assert parse_posts("https://t.me/c/1234567890/7/55") == [(1234567890, 55, 55)]


def test_range_and_reverse_range():
    assert parse_posts("https://t.me/c/42/10-25") == [(42, 10, 25)]
    assert parse_posts("https://t.me/c/42/25-10") == [(42, 10, 25)]


def test_query_string_ignored():
    assert parse_posts("https://t.me/somechan/9?single") == [("somechan", 9, 9)]


def test_invites():
    assert parse_invites("https://t.me/+AbC_d-12") == ["AbC_d-12"]
    assert parse_invites("t.me/joinchat/XyZ123") == ["XyZ123"]
    assert parse_posts("https://t.me/+AbC_d-12") == []
    assert parse_posts("t.me/joinchat/12345") == []


def test_multiple_links():
    text = "https://t.me/c/1/2 and https://t.me/chan/3"
    assert parse_posts(text) == [(1, 2, 2), ("chan", 3, 3)]
