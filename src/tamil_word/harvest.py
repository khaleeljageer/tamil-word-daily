"""Download the Wiktionary pages of common English words into the local cache."""

import sqlite3

from wordfreq import top_n_list

from tamil_word.wiktionary import Wiktionary

MIN_LENGTH = 4


def common_words(limit: int) -> list[str]:
    """Common English words, most frequent first."""
    words = top_n_list("en", limit)
    return [w for w in words if w.isascii() and w.isalpha() and len(w) >= MIN_LENGTH]


def harvest(db: sqlite3.Connection, wiki: Wiktionary, limit: int) -> None:
    cached = {row[0] for row in db.execute("SELECT requested FROM pages")}
    todo = [w for w in common_words(limit) if w not in cached]
    done = 0
    for pages in wiki.pages(todo):
        with db:
            db.executemany(
                "INSERT OR REPLACE INTO pages(requested, title, page_id, revision_id, wikitext)"
                " VALUES (?, ?, ?, ?, ?)",
                [(p.requested, p.title, p.page_id, p.revision_id, p.wikitext) for p in pages],
            )
        done += len(pages)
        print(f"{done}/{len(todo)} words checked", flush=True)
