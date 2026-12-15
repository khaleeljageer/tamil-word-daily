from pathlib import Path

import pytest

from tamil_word.config import ConfigError, Settings
from tamil_word.message import render

BASE = {
    "url": "https://ta.wiktionary.org/wiki/password",
    "license": "CC BY-SA 4.0",
    "heading": "தினம் ஒரு தமிழ்ச்சொல்",
    "hashtag": "தினம்ஒருதமிழ்ச்சொல்",
}


def test_single_equivalent():
    assert render(english="password", tamil=["கடவுச்சொல்"], **BASE) == (
        "*தினம் ஒரு தமிழ்ச்சொல்*\n\n"
        "ஆங்கிலம்: *Password*\n"
        "தமிழ்: *கடவுச்சொல்*\n\n"
        "மூலம்: தமிழ் விக்சனரி (CC BY-SA 4.0)\n"
        "https://ta.wiktionary.org/wiki/password\n\n"
        "#தினம்ஒருதமிழ்ச்சொல்"
    )


def test_several_equivalents_are_listed():
    text = render(english="lion", tamil=["சிங்கம்", "அரிமா"], **BASE)
    assert "தமிழ்:\n• சிங்கம்\n• அரிமா\n" in text


def test_source_can_be_left_out():
    assert "மூலம்" not in render(english="a", tamil=["அ"], include_source=False, **BASE)


def test_defaults_are_safe(tmp_path):
    settings = Settings.load(env={}, env_file=tmp_path / "none")
    assert settings.dry_run is True and settings.channel_id == ""


def test_env_file_with_comments_and_environment_override(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("WHATSAPP_CHANNEL_ID=1@newsletter   # mine\nDRY_RUN=false\n")
    settings = Settings.load(env={"DRY_RUN": "true"}, env_file=env_file)
    assert settings.channel_id == "1@newsletter" and settings.dry_run is True


@pytest.mark.parametrize(
    "env",
    [
        {"WHATSAPP_CHANNEL_ID": "12345"},
        {"DRY_RUN": "maybe"},
        {"RETRY_COUNT": "-1"},
        {"TZ": "Mars/Base"},
    ],
)
def test_invalid_settings_are_refused(env):
    with pytest.raises(ConfigError):
        Settings.load(env=env, env_file=Path("/nonexistent"))
