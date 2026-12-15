"""Copies of the vocabulary database: the publishing history cannot be rebuilt."""

import sqlite3
from datetime import date, datetime
from pathlib import Path

KEEP = 14


def _check(path: Path) -> None:
    db = sqlite3.connect(path)
    try:
        result = db.execute("PRAGMA integrity_check").fetchone()[0]
        db.execute("SELECT count(*) FROM history").fetchone()
    finally:
        db.close()
    if result != "ok":
        raise RuntimeError(f"{path} is damaged: {result}")


def _copy(source: Path, target: Path) -> None:
    partial = target.with_suffix(".partial")
    partial.unlink(missing_ok=True)
    src, dst = sqlite3.connect(source), sqlite3.connect(partial)
    try:
        src.backup(dst)  # safe while the database is in use
        # The copy would inherit WAL mode; make it one self-contained file before renaming it.
        dst.execute("PRAGMA journal_mode = DELETE")
    finally:
        src.close()
        dst.close()
    _check(partial)
    partial.replace(target)


def backup(database: Path, folder: Path, day: date, keep: int = KEEP) -> Path:
    """Write today's copy, verify it, and keep only the newest `keep` daily copies."""
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"vocabulary-{day.isoformat()}.db"
    _copy(database, target)
    for old in sorted(folder.glob("vocabulary-*.db"))[:-keep]:
        old.unlink()
    return target


def latest(folder: Path) -> Path | None:
    copies = sorted(folder.glob("vocabulary-*.db"))
    return copies[-1] if copies else None


def age_in_days(copy: Path, today: date) -> int:
    return (today - date.fromisoformat(copy.stem.removeprefix("vocabulary-"))).days


def restore(copy: Path, database: Path, folder: Path) -> Path:
    """Replace the database with a backup. The current one is saved first; returns its path."""
    _check(copy)
    folder.mkdir(parents=True, exist_ok=True)
    saved = folder / f"before-restore-{datetime.now():%Y%m%d-%H%M%S}.db"
    if database.exists():
        _copy(database, saved)
    src, dst = sqlite3.connect(copy), sqlite3.connect(database)
    try:
        src.backup(dst)
    finally:
        src.close()
        dst.close()
    _check(database)
    return saved
