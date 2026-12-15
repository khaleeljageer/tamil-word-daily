import sqlite3
from datetime import date

import pytest

from tamil_word import backup, db, health, service, wordqueue
from tamil_word.vocabulary import Word

CHANNEL = "1@newsletter"
DAY = date(2026, 12, 16)


@pytest.fixture
def database(tmp_path):
    database = db.connect(tmp_path / "v.db")
    words = [Word(f"w{i}", ("சொல்",), "u", i, 1) for i in range(40)]
    wordqueue.refill(database, words)
    return database


def history_row(database, status, error=None):
    with database:
        database.execute(
            "INSERT INTO history (vocabulary_id, publishing_date, channel_id, message_content,"
            " status, error_message) VALUES (1, ?, ?, 'x', ?, ?)",
            (DAY.isoformat(), CHANNEL, status, error),
        )


def test_backup_is_verified_and_old_copies_are_pruned(tmp_path, database):
    folder = tmp_path / "backups"
    for day in range(1, 6):
        backup.backup(tmp_path / "v.db", folder, date(2026, 12, day), keep=3)
    names = sorted(p.name for p in folder.iterdir())  # no -wal, -shm or .partial left over
    assert names == [
        "vocabulary-2026-12-03.db",
        "vocabulary-2026-12-04.db",
        "vocabulary-2026-12-05.db",
    ]
    assert backup.age_in_days(backup.latest(folder), date(2026, 12, 7)) == 2


def test_restore_brings_history_back_and_keeps_the_replaced_database(tmp_path, database):
    folder = tmp_path / "backups"
    history_row(database, "PUBLISHED")
    copy = backup.backup(tmp_path / "v.db", folder, DAY)
    with database:
        database.execute("DELETE FROM history")
    database.close()
    saved = backup.restore(copy, tmp_path / "v.db", folder)
    assert db.connect(tmp_path / "v.db").execute("SELECT count(*) FROM history").fetchone()[0] == 1
    assert saved.exists()


def test_damaged_backup_is_refused(tmp_path, database):
    bad = tmp_path / "bad.db"
    bad.write_bytes(b"not a database" * 100)
    with pytest.raises(sqlite3.DatabaseError):
        backup.restore(bad, tmp_path / "v.db", tmp_path / "backups")
    assert (
        db.connect(tmp_path / "v.db").execute("SELECT count(*) FROM vocabulary").fetchone()[0] == 40
    )


def test_all_fine_after_a_post_with_a_fresh_backup(tmp_path, database):
    history_row(database, "PUBLISHED")
    backup.backup(tmp_path / "v.db", tmp_path / "b", DAY)
    assert health.problems(database, CHANNEL, DAY, tmp_path / "b") == []


def test_skipped_day_is_fine(tmp_path, database):
    service.skip(database, CHANNEL, DAY)
    backup.backup(tmp_path / "v.db", tmp_path / "b", DAY)
    assert health.problems(database, CHANNEL, DAY, tmp_path / "b") == []


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (None, "no attempt"),
        ("FAILED", "FAILED"),
        ("UNKNOWN", "resolve"),
        ("PROCESSING", "PROCESSING"),
    ],
)
def test_missing_post_is_reported(tmp_path, database, status, expected):
    if status:
        history_row(database, status, "offline")
    backup.backup(tmp_path / "v.db", tmp_path / "b", DAY)
    issues = health.problems(database, CHANNEL, DAY, tmp_path / "b")
    assert any(expected in issue for issue in issues)


def test_missing_or_old_backup_and_low_queue_are_reported(tmp_path, database):
    history_row(database, "PUBLISHED")
    issues = health.problems(database, CHANNEL, DAY, tmp_path / "none")
    assert any("no database backup" in i for i in issues)
    backup.backup(tmp_path / "v.db", tmp_path / "b", date(2026, 12, 10))
    database.execute("UPDATE vocabulary SET status = 'rejected' WHERE id > 5")
    issues = health.problems(database, CHANNEL, DAY, tmp_path / "b")
    assert any("6 days old" in i for i in issues)
    assert any("Only 4 words" in i for i in issues)  # 5 left, 1 already used


def test_alert_text():
    text = health.alert_text("தினம் ஒரு தமிழ்ச்சொல்", DAY, ["a", "b"])
    assert text.endswith("2026-12-16\n\n• a\n• b")
