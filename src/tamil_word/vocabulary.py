"""Choose which cached pages are good enough to publish."""

import random
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

from tamil_word.extract import equivalents, extract

BLOCKLIST = Path("config/blocklist.txt")
MAX_EQUIVALENTS = 3


@dataclass(frozen=True)
class Word:
    english: str
    tamil: tuple[str, ...]
    url: str
    page_id: int
    revision_id: int


def read_blocklist(path: Path = BLOCKLIST) -> set[str]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return {word.lower() for line in lines for word in line.split("#")[0].split()}


def publishable(db: sqlite3.Connection, blocked: set[str] | None = None) -> list[Word]:
    """Words whose meanings are wiki links, the best sign that an editor curated them."""
    blocked = read_blocklist() if blocked is None else blocked
    words: dict[int, Word] = {}  # keyed by page, so redirects cannot cause repeats
    for row in db.execute("SELECT * FROM pages WHERE page_id IS NOT NULL ORDER BY rowid"):
        if row["requested"] in blocked or row["title"].lower() in blocked:
            continue
        senses = extract(row["wikitext"])
        if not senses or not senses[0].linked:
            continue
        words.setdefault(
            row["page_id"],
            Word(
                english=row["title"],
                tamil=tuple(equivalents([s for s in senses if s.linked], MAX_EQUIVALENTS)),
                url="https://ta.wiktionary.org/wiki/" + quote(row["title"].replace(" ", "_")),
                page_id=row["page_id"],
                revision_id=row["revision_id"],
            ),
        )
    return list(words.values())


def sample(words: list[Word], count: int, seed: int = 2026) -> list[Word]:
    return random.Random(seed).sample(words, min(count, len(words)))
