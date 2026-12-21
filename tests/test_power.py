import sqlite3
from datetime import UTC, date, datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from tamil_word import db, power
from tamil_word.config import ConfigError, Settings

IST = ZoneInfo("Asia/Kolkata")
WAKE = time(7, 45)


def at(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=IST)


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        ("2026-12-21 08:30", "2026-12-22 07:45"),  # after posting: tomorrow
        ("2026-12-21 03:00", "2026-12-21 07:45"),  # booted at night: this morning
        ("2026-12-21 07:40", "2026-12-22 07:45"),  # too close: could fire mid-shutdown
        ("2026-12-31 23:59", "2027-01-01 07:45"),  # year end
    ],
)
def test_next_wake(now, expected):
    assert power.next_wake(at(now), WAKE, IST) == at(expected)


def test_next_wake_accepts_utc():
    utc = at("2026-12-21 08:30").astimezone(UTC)
    assert power.next_wake(utc, WAKE, IST) == at("2026-12-22 07:45")


class FakeAlarm:
    """An empty wakealarm file, as the kernel shows when no alarm is set."""

    def __init__(self, folder):
        (folder / "wakealarm").write_text("")


def test_set_alarm_writes_and_reads_back(tmp_path):
    FakeAlarm(tmp_path)
    when = at("2026-12-22 07:45")
    power.set_alarm(when, tmp_path)
    assert (tmp_path / "wakealarm").read_text() == str(int(when.timestamp()))


def test_set_alarm_without_rtc(tmp_path):
    with pytest.raises(power.PowerError, match="No RTC"):
        power.set_alarm(at("2026-12-22 07:45"), tmp_path)


def test_set_alarm_detects_a_wrong_read_back(tmp_path, monkeypatch):
    FakeAlarm(tmp_path)
    real = type(tmp_path).read_text

    def lose_alarm(self, *args, **kwargs):
        return "" if self.name == "wakealarm" else real(self, *args, **kwargs)

    monkeypatch.setattr(type(tmp_path), "read_text", lose_alarm)
    with pytest.raises(power.PowerError, match="reads back empty"):
        power.set_alarm(at("2026-12-22 07:45"), tmp_path)


def test_reasons_to_stay_on(tmp_path):
    flag = tmp_path / "stay-on"
    assert power.reasons_to_stay_on(flag, list, lambda: None) == []
    flag.touch()
    reasons = power.reasons_to_stay_on(flag, lambda: ["admin"], lambda: "clock off")
    assert reasons == [f"{flag} exists", "logged in over SSH: admin", "clock off"]


def test_clock_problem_spots_rtc_drift(tmp_path, monkeypatch):
    class Synced:
        stdout = "yes\n"

    monkeypatch.setattr(power.subprocess, "run", lambda *a, **k: Synced())
    (tmp_path / "since_epoch").write_text("1000")
    assert power.clock_problem(tmp_path, now=1030) is None
    assert "seconds off" in power.clock_problem(tmp_path, now=2000)
    Synced.stdout = "no\n"
    assert "not synchronised" in power.clock_problem(tmp_path, now=1000)


@pytest.fixture
def database(tmp_path) -> sqlite3.Connection:
    return db.connect(tmp_path / "v.db")


def test_day_problem(database):
    day = date(2026, 12, 21)
    assert "not been posted" in power.day_problem(database, "c@newsletter", day)
    database.execute(
        "INSERT INTO vocabulary (english_word, normalized_word, tamil_equivalents, source_url,"
        " source_page_id, source_revision_id, position) VALUES ('a', 'a', '[]', 'u', 1, 1, 1)"
    )
    for status, expected in (("FAILED", "FAILED"), ("PUBLISHED", None), ("SKIPPED", None)):
        database.execute("DELETE FROM history")
        database.execute(
            "INSERT INTO history (channel_id, publishing_date, vocabulary_id, message_content,"
            " status) VALUES ('c@newsletter', ?, 1, 'text', ?)",
            (day.isoformat(), status),
        )
        problem = power.day_problem(database, "c@newsletter", day)
        assert (problem is None) if expected is None else expected in problem


def test_power_settings():
    settings = Settings.load(
        {"POWER_SAVING": "true", "WAKE_TIME": "06:30"}, env_file=Path("/nonexistent/.env")
    )
    assert settings.power_saving and settings.wake_time == time(6, 30)
    assert not Settings.load({}, env_file=Path("/nonexistent/.env")).power_saving
    with pytest.raises(ConfigError, match="WAKE_TIME"):
        Settings.load({"WAKE_TIME": "7.45am"}, env_file=Path("/nonexistent/.env"))


def test_only_remote_logins_count():
    who = (
        "admin    sshd         2026-12-21 07:40 (192.168.0.13)\n"
        "admin    seat0        2026-12-19 16:31\n"
        "admin    tty1         2026-12-19 16:31\n"
    )
    assert power.remote_logins(who) == ["admin"]
    assert power.remote_logins("admin    tty1         2026-12-19 16:31\n") == []
