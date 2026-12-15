"""The daily check after posting time: is anything wrong that a person should know?"""

import sqlite3
from datetime import date
from pathlib import Path

from tamil_word import backup, wordqueue

LOW_QUEUE = 30


def problems(db: sqlite3.Connection, channel: str, today: date, backups: Path) -> list[str]:
    found = []
    row = db.execute(
        "SELECT status, retry_count, error_message FROM history"
        " WHERE channel_id = ? AND publishing_date = ?",
        (channel, today.isoformat()),
    ).fetchone()
    if row is None:
        found.append("Today's word was not posted: no attempt was made.")
    elif row["status"] not in ("PUBLISHED", "SKIPPED"):
        detail = f" ({row['error_message']})" if row["error_message"] else ""
        found.append(
            f"Today's word was not posted: {row['status']} after"
            f" {row['retry_count']} retries{detail}."
        )
    if row is not None and row["status"] == "UNKNOWN":
        found.append(
            "Check the channel, then run: tamil-word resolve --published or --not-published"
        )

    copy = backup.latest(backups)
    if copy is None:
        found.append("There is no database backup.")
    elif (days := backup.age_in_days(copy, today)) > 1:
        found.append(f"The newest database backup is {days} days old.")

    ready = len(wordqueue.upcoming(db, LOW_QUEUE))
    if ready < LOW_QUEUE:
        found.append(f"Only {ready} words are left in the queue. Run fetch, then refill.")
    return found


def alert_text(heading: str, today: date, issues: list[str]) -> str:
    lines = "\n".join(f"• {issue}" for issue in issues)
    return f"⚠️ {heading}: problem on {today.isoformat()}\n\n{lines}"
