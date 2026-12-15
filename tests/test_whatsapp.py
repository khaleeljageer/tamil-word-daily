from types import SimpleNamespace

import pytest
from neonize.proto.Neonize_pb2 import NewsletterMetadata

from tamil_word.whatsapp import WhatsAppError, list_channels, pick_channel, run_session


def meta(user: str, role: str) -> NewsletterMetadata:
    m = NewsletterMetadata()
    m.ID.User, m.ID.Server = user, "newsletter"
    m.ID.RawAgent = m.ID.Device = m.ID.Integrator = 0
    m.ID.IsEmpty = False
    m.ThreadMeta.Name.Text = f"channel {user}"
    m.ViewerMeta.Role = (
        m.ViewerMeta.DESCRIPTOR.fields_by_name["Role"].enum_type.values_by_name[role].number
    )
    return m


@pytest.fixture
def channels():
    metas = [meta("1", "OWNER"), meta("2", "SUBSCRIBER"), meta("3", "ADMIN")]
    return list_channels(SimpleNamespace(get_subscribed_newletters=lambda: metas))


def test_lists_ids_names_and_roles(channels):
    assert [(c.id, c.name, c.can_post) for c in channels] == [
        ("1@newsletter", "channel 1", True),
        ("2@newsletter", "channel 2", False),
        ("3@newsletter", "channel 3", True),
    ]


def test_picks_only_the_exact_channel(channels):
    assert pick_channel(channels, "3@newsletter").name == "channel 3"
    with pytest.raises(WhatsAppError, match="not found"):
        pick_channel(channels, "3")


def test_refuses_channel_we_cannot_post_to(channels):
    with pytest.raises(WhatsAppError, match="SUBSCRIBER"):
        pick_channel(channels, "2@newsletter")


def test_needs_login_first(tmp_path):
    with pytest.raises(WhatsAppError, match="auth"):
        run_session(tmp_path / "none.db", lambda c: None, timeout=1)
