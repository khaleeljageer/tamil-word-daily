"""WhatsApp Channel access through neonize."""

import os
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from neonize.client import NewClient
from neonize.events import ConnectedEv, ConnectFailureEv, LoggedOutEv
from neonize.proto.Neonize_pb2 import NewsletterViewerMetadata
from neonize.utils.jid import Jid2String

POSTING_ROLES = {"OWNER", "ADMIN"}


class WhatsAppError(Exception):
    """A failure with a message fit to show the user."""


@dataclass(frozen=True)
class Channel:
    id: str
    name: str
    role: str
    jid: object

    @property
    def can_post(self) -> bool:
        return self.role in POSTING_ROLES


def run_session[T](
    session: Path, action: Callable[[NewClient], T], *, timeout: float, allow_qr: bool = False
) -> T:
    """Connect, run `action` once logged in, then disconnect.

    connect() blocks until stop() is called, so the action runs on its own thread.
    """
    if not allow_qr and not session.exists():
        raise WhatsAppError("Not logged in. Run: uv run tamil-word auth")
    os.umask(0o077)  # the session file gives full access to the account
    session.parent.mkdir(parents=True, exist_ok=True)

    client = NewClient(str(session))
    ready = threading.Event()
    result: list[T] = []
    errors: list[Exception] = []

    def fail(message: str) -> None:
        errors.append(WhatsAppError(message))
        ready.set()

    @client.event(ConnectedEv)
    def _connected(_client, _event) -> None:
        ready.set()

    @client.event(LoggedOutEv)
    def _logged_out(_client, _event) -> None:
        fail("WhatsApp has logged this device out. Run auth again.")

    @client.event(ConnectFailureEv)
    def _refused(_client, event) -> None:
        fail(f"WhatsApp refused the connection: {event.Message or event.Reason}")

    if not allow_qr:

        @client.qr
        def _needs_login(_client, _data) -> None:
            fail("The saved login is no longer valid. Run auth again.")

    def work() -> None:
        try:
            if not ready.wait(timeout):
                raise WhatsAppError(f"Could not connect within {timeout:.0f} seconds.")
            if not errors:
                result.append(action(client))
        except Exception as exc:  # noqa: BLE001 - re-raised on the main thread
            errors.append(exc)
        finally:
            client.stop()

    worker = threading.Thread(target=work, daemon=True)
    worker.start()
    client.connect()
    worker.join(5)

    if errors:
        raise errors[0]
    if not result:
        raise WhatsAppError("The connection closed before the work finished.")
    return result[0]


def list_channels(client: NewClient) -> list[Channel]:
    role_name = NewsletterViewerMetadata.DESCRIPTOR.fields_by_name[
        "Role"
    ].enum_type.values_by_number
    return [
        Channel(
            id=Jid2String(meta.ID),
            name=meta.ThreadMeta.Name.Text,
            role=role_name[meta.ViewerMeta.Role].name,
            jid=meta.ID,
        )
        for meta in client.get_subscribed_newletters()
    ]


def pick_channel(channels: list[Channel], channel_id: str) -> Channel:
    """Return the exact channel, refusing any we are not allowed to post to."""
    for channel in channels:
        if channel.id == channel_id:
            if not channel.can_post:
                raise WhatsAppError(f"You are only a {channel.role} of {channel.name!r}.")
            return channel
    raise WhatsAppError(f"Channel {channel_id!r} was not found. Run: uv run tamil-word channels")


def recent_texts(client: NewClient, channel: Channel, count: int = 5) -> list[str]:
    """Texts of the latest posts. A post whose content is not returned gives ""."""
    messages = client.get_newsletter_messages(channel.jid, count, 0)
    return [m.Message.conversation or m.Message.extendedTextMessage.text for m in messages]
