"""Runs one WhatsApp job in its own process, so a crash in the Go library cannot
take the publishing run with it.

Reads a JSON job on stdin and reports on stdout as lines starting with MARK.
Other stdout lines (the library prints some) are ignored by the parent.
"""

import json
import sys
from pathlib import Path

from neonize.utils import build_jid

from tamil_word import whatsapp

MARK = "@@tamil-word "
RECENT = 20  # how many channel posts to search when checking


def report(**event) -> None:
    print(MARK + json.dumps(event, ensure_ascii=False), flush=True)


def is_posted(texts: list[str], text: str) -> bool:
    """True if found. "Not found" is only trusted when every recent post could be read:
    WhatsApp returns some posts (deleted ones, at least) with no content, and one of
    those could be ours."""
    if any(t.strip() == text.strip() for t in texts):
        return True
    unreadable = sum(1 for t in texts if not t.strip())
    if unreadable:
        raise whatsapp.WhatsAppError(f"{unreadable} of the last {len(texts)} posts had no text")
    return False


def main() -> None:
    job = json.load(sys.stdin)
    session, timeout = Path(job["session"]), job["timeout"]

    def send(client):
        channel = whatsapp.pick_channel(whatsapp.list_channels(client), job["channel_id"])
        report(event="attempting")  # from here on, the post may go out
        return client.send_message(channel.jid, job["text"]).ID

    def find(client):
        channels = whatsapp.list_channels(client)
        channel = next((c for c in channels if c.id == job["channel_id"]), None)
        if channel is None:
            raise whatsapp.WhatsAppError(f"Channel {job['channel_id']} not found")
        texts = whatsapp.recent_texts(client, channel, RECENT)
        return is_posted(texts, job["text"])

    def notify(client):
        me = client.get_me().JID
        return client.send_message(build_jid(me.User), job["text"]).ID

    try:
        if job["action"] == "notify":
            report(event="sent", id=whatsapp.run_session(session, notify, timeout=timeout))
        elif job["action"] == "send":
            report(event="sent", id=whatsapp.run_session(session, send, timeout=timeout))
        else:
            report(event="checked", found=whatsapp.run_session(session, find, timeout=timeout))
    except Exception as exc:  # noqa: BLE001 - reported to the parent, which decides
        report(event="error", error=f"{type(exc).__name__}: {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()
