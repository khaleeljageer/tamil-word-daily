"""The daily publishing workflow.

Never post twice: the day's row is committed as PROCESSING before anything is sent.
If the result is unclear the row becomes UNKNOWN. The next run reads the channel: if the
post is there it is recorded, if it is certainly not there it is retried, and if the channel
cannot be read nothing is sent until a person resolves it.
"""

import fcntl
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from tamil_word import message, wordqueue
from tamil_word.config import Settings
from tamil_word.publishers import Publisher, PublishFailed


class Busy(Exception):
    """Another run is publishing right now."""


class NeedsAttention(Exception):
    """A person has to decide before anything more is posted."""


@dataclass(frozen=True)
class Result:
    status: str  # PUBLISHED, SKIPPED, FOUND, FAILED, ALREADY_DONE, GAVE_UP, PREVIEW or UNCERTAIN
    text: str
    english: str | None = None


@contextmanager
def single_run(lock_file: Path) -> Iterator[None]:
    lock_file.parent.mkdir(parents=True, exist_ok=True)
    with lock_file.open("w") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise Busy("Another publishing run is in progress.") from exc
        yield  # the lock ends when the file closes, even if the process is killed


def _set(db: sqlite3.Connection, row_id: int, **fields) -> None:
    assignments = ", ".join(f"{name} = ?" for name in fields)
    with db:
        db.execute(
            f"UPDATE history SET {assignments}, updated_at = datetime('now') WHERE id = ?",
            [*fields.values(), row_id],
        )


def _render(settings: Settings, word: wordqueue.QueuedWord) -> str:
    return message.render(
        english=word.english,
        tamil=word.tamil[: settings.max_equivalents],
        url=word.url,
        license=word.license,
        heading=settings.heading,
        hashtag=settings.hashtag,
        include_source=settings.include_source,
    )


def choose(
    db: sqlite3.Connection, settings: Settings, blocked: set[str], *, dry_run: bool
) -> tuple[wordqueue.QueuedWord, str]:
    """Take the next valid word, rejecting invalid ones (only noted, not saved, in a dry run)."""
    candidates = wordqueue.upcoming(db, settings.max_attempts)
    for word in candidates:
        reason = wordqueue.problem(word, blocked)
        text = _render(settings, word) if reason is None else ""
        if reason is None and len(text) > settings.max_message_length:
            reason = f"message longer than {settings.max_message_length} characters"
        if reason is None:
            return word, text
        if not dry_run:
            wordqueue.reject(db, word.id, reason)
    if not candidates:
        raise NeedsAttention("The word queue is empty. Run: uv run tamil-word refill")
    raise NeedsAttention(f"None of the next {len(candidates)} words passed validation.")


def publish(
    db: sqlite3.Connection,
    settings: Settings,
    publisher: Publisher,
    *,
    today: date,
    blocked: set[str],
    dry_run: bool,
) -> Result:
    channel = settings.require_channel()
    day = today.isoformat()
    row = db.execute(
        "SELECT h.*, v.english_word FROM history h JOIN vocabulary v ON v.id = h.vocabulary_id"
        " WHERE h.channel_id = ? AND h.publishing_date = ?",
        (channel, day),
    ).fetchone()

    if row is None:
        word, text = choose(db, settings, blocked, dry_run=dry_run)
        english = word.english
        if dry_run:
            return Result("PREVIEW", text, english)
        with db:
            row_id = db.execute(
                "INSERT INTO history (vocabulary_id, publishing_date, channel_id,"
                " message_content, status) VALUES (?, ?, ?, ?, 'PENDING')",
                (word.id, day, channel, text),
            ).lastrowid
        word_id = word.id
    else:
        row_id, word_id, text, english = (
            row["id"],
            row["vocabulary_id"],
            row["message_content"],
            row["english_word"],
        )
        status = row["status"]
        if status == "SKIPPED":
            return Result("SKIPPED", "", None)
        if status == "PUBLISHED":
            return Result("ALREADY_DONE", text, english)
        if status in ("PROCESSING", "UNKNOWN"):
            if dry_run:
                return Result("UNCERTAIN", text, english)
            if status == "PROCESSING":  # an earlier run died while sending
                _set(db, row_id, status="UNKNOWN", error_message="interrupted while sending")
            if _check_channel(db, publisher, channel, row_id, word_id, text, english):
                return Result("FOUND", text, english)
        if _retry_count(db, row_id) >= settings.retry_count:
            return Result("GAVE_UP", text, english)
        if dry_run:
            return Result("PREVIEW", text, english)

    _set(db, row_id, status="PROCESSING")
    try:
        message_id = publisher.send(channel, text)
    except PublishFailed as exc:
        _set(
            db,
            row_id,
            status="FAILED",
            error_message=str(exc)[:500],
            retry_count=_retry_count(db, row_id) + 1,
        )
        return Result("FAILED", text, english)
    except BaseException as exc:
        _set(db, row_id, status="UNKNOWN", error_message=repr(exc)[:500])
        raise
    with db:
        db.execute(
            "UPDATE history SET status = 'PUBLISHED', message_id = ?, error_message = NULL,"
            " published_at = datetime('now'), updated_at = datetime('now') WHERE id = ?",
            (message_id, row_id),
        )
        db.execute("UPDATE vocabulary SET status = 'published' WHERE id = ?", (word_id,))
    return Result("PUBLISHED", text, english)


def _retry_count(db: sqlite3.Connection, row_id: int) -> int:
    return db.execute("SELECT retry_count FROM history WHERE id = ?", (row_id,)).fetchone()[0]


def _check_channel(
    db: sqlite3.Connection,
    publisher: Publisher,
    channel: str,
    row_id: int,
    word_id: int,
    text: str,
    english: str,
) -> bool:
    """Settle an uncertain post by reading the channel. True if it was posted."""
    try:
        found = publisher.find(channel, text)
    except Exception as exc:
        _set(db, row_id, error_message=f"channel check failed: {exc}"[:500])
        raise NeedsAttention(
            f"Today's post of {english!r} may or may not have gone out, and the channel could not"
            f" be checked ({exc}). Look at the channel, then run:"
            " uv run tamil-word resolve --published (or --not-published)"
        ) from exc
    if found:
        with db:
            db.execute(
                "UPDATE history SET status = 'PUBLISHED', error_message = 'found in channel',"
                " published_at = datetime('now'), updated_at = datetime('now') WHERE id = ?",
                (row_id,),
            )
            db.execute("UPDATE vocabulary SET status = 'published' WHERE id = ?", (word_id,))
        return True
    _set(
        db,
        row_id,
        status="FAILED",
        error_message="not found in channel after an uncertain send",
        retry_count=_retry_count(db, row_id) + 1,
    )
    return False


def skip(db: sqlite3.Connection, channel: str, day: date) -> None:
    """Post nothing on this day, even if publish runs."""
    row = db.execute(
        "SELECT id, status FROM history WHERE channel_id = ? AND publishing_date = ?",
        (channel, day.isoformat()),
    ).fetchone()
    if row is not None and row["status"] != "FAILED":
        raise NeedsAttention(f"{day} is already {row['status']}; it cannot be skipped.")
    with db:
        if row is not None:
            db.execute(
                "UPDATE history SET status = 'SKIPPED', updated_at = datetime('now') WHERE id = ?",
                (row["id"],),
            )
            return
        placeholder = db.execute("SELECT id FROM vocabulary LIMIT 1").fetchone()
        if placeholder is None:
            raise NeedsAttention("The word queue is empty. Run: uv run tamil-word refill")
        db.execute(
            "INSERT INTO history (vocabulary_id, publishing_date, channel_id, message_content,"
            " status) VALUES (?, ?, ?, '', 'SKIPPED')",
            (placeholder["id"], day.isoformat(), channel),
        )


def unskip(db: sqlite3.Connection, channel: str, day: date) -> None:
    """Undo skip: the day will be posted by the next publishing run."""
    with db:
        removed = db.execute(
            "DELETE FROM history WHERE channel_id = ? AND publishing_date = ? AND status = 'SKIPPED'",
            (channel, day.isoformat()),
        ).rowcount
    if not removed:
        raise NeedsAttention(f"{day} is not marked as skipped.")


def resolve(db: sqlite3.Connection, channel: str, day: date, *, published: bool) -> str:
    """Record what a person saw in the channel for an UNKNOWN post."""
    row = db.execute(
        "SELECT id, vocabulary_id, status FROM history"
        " WHERE channel_id = ? AND publishing_date = ?",
        (channel, day.isoformat()),
    ).fetchone()
    if row is None or row["status"] not in ("UNKNOWN", "PROCESSING"):
        raise NeedsAttention(f"There is no uncertain post on {day}.")
    with db:
        if published:
            db.execute(
                "UPDATE history SET status = 'PUBLISHED', published_at = datetime('now'),"
                " error_message = 'confirmed by hand', updated_at = datetime('now') WHERE id = ?",
                (row["id"],),
            )
            db.execute(
                "UPDATE vocabulary SET status = 'published' WHERE id = ?", (row["vocabulary_id"],)
            )
        else:
            db.execute(
                "UPDATE history SET status = 'FAILED', error_message = 'not posted, confirmed by"
                " hand', updated_at = datetime('now') WHERE id = ?",
                (row["id"],),
            )
    return "PUBLISHED" if published else "FAILED"
