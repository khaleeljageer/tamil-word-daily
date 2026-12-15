"""The queue of words waiting to be published."""

import json
import random
import re
import sqlite3
import unicodedata
from dataclasses import dataclass

from tamil_word.vocabulary import Word

TAMIL_TERM = re.compile(r"[஀-௿]+(?:[ -][஀-௿]+)*")
ENGLISH_WORD = re.compile(r"[A-Za-z]+(?:[ '-][A-Za-z]+)*")
# Words tied to a day. A skipped day only borrows its word, so that word stays in the queue.
USED = "SELECT vocabulary_id FROM history WHERE status <> 'SKIPPED'"


def normalize(word: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", word).casefold().split())


@dataclass(frozen=True)
class QueuedWord:
    id: int
    english: str
    tamil: list[str]
    url: str
    license: str

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "QueuedWord":
        return cls(
            row["id"],
            row["english_word"],
            json.loads(row["tamil_equivalents"]),
            row["source_url"],
            row["source_license"],
        )


def refill(db: sqlite3.Connection, words: list[Word], rng: random.Random | None = None) -> int:
    """Add new words at random places in the queue. Returns how many were added."""
    rng = rng or random.Random()
    before = db.total_changes
    with db:
        db.executemany(
            "INSERT OR IGNORE INTO vocabulary (english_word, normalized_word, tamil_equivalents,"
            " source_url, source_page_id, source_revision_id, position)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    w.english,
                    normalize(w.english),
                    json.dumps(list(w.tamil), ensure_ascii=False),
                    w.url,
                    w.page_id,
                    w.revision_id,
                    rng.random(),
                )
                for w in words
            ],
        )
    return db.total_changes - before


def upcoming(db: sqlite3.Connection, count: int) -> list[QueuedWord]:
    rows = db.execute(
        "SELECT * FROM vocabulary WHERE status = 'ready'"
        f" AND id NOT IN ({USED}) ORDER BY position LIMIT ?",
        (count,),
    )
    return [QueuedWord.from_row(row) for row in rows]


def reject(db: sqlite3.Connection, word_id: int, reason: str) -> None:
    with db:
        db.execute(
            "UPDATE vocabulary SET status = 'rejected', reason = ? WHERE id = ? AND status = 'ready'",
            (reason, word_id),
        )


def reject_word(db: sqlite3.Connection, english: str, reason: str) -> bool:
    row = db.execute(
        "SELECT id FROM vocabulary WHERE normalized_word = ? AND status = 'ready'"
        f" AND id NOT IN ({USED})",
        (normalize(english),),
    ).fetchone()
    if row:
        reject(db, row["id"], reason)
    return row is not None


def problem(word: QueuedWord, blocked: set[str]) -> str | None:
    """Why a word must not be published, or None if it is fine."""
    if not ENGLISH_WORD.fullmatch(word.english.strip()):
        return "English word is empty or malformed"
    if normalize(word.english) in blocked:
        return "on the blocklist"
    if not word.tamil:
        return "no Tamil equivalent"
    if not all(TAMIL_TERM.fullmatch(term) for term in word.tamil):
        return "a Tamil equivalent contains non-Tamil text"
    return None


def counts(db: sqlite3.Connection) -> dict[str, int]:
    rows = db.execute("SELECT status, count(*) FROM vocabulary GROUP BY status")
    return {status: n for status, n in rows}
