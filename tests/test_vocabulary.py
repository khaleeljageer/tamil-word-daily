import httpx

from tamil_word import db, vocabulary
from tamil_word.wiktionary import Wiktionary


def cache(tmp_path, rows):
    database = db.connect(tmp_path / "v.db")
    database.executemany(
        "INSERT INTO pages(requested,title,page_id,revision_id,wikitext) VALUES (?,?,?,?,?)", rows
    )
    return database


def test_only_linked_unblocked_unique_words_are_published(tmp_path):
    database = cache(
        tmp_path,
        [
            ("gift", "gift", 1, 10, "# [[பரிசு]]; அன்பளிப்பு\n# கொடை"),
            ("gifts", "gift", 1, 10, "# [[பரிசு]]"),  # redirect to the same page
            ("struck", "struck", 2, 20, "# ஒரு வகை"),  # not linked
            ("jesus", "jesus", 3, 30, "# [[இயேசு]]"),  # blocked
            ("nopage", "nopage", None, None, None),
        ],
    )
    words = vocabulary.publishable(database, blocked={"jesus"})
    assert [(w.english, w.tamil) for w in words] == [("gift", ("பரிசு", "அன்பளிப்பு"))]


def test_client_retries_after_rate_limit_and_maps_redirects_and_missing_pages():
    page = {
        "title": "colour",
        "pageid": 5,
        "revisions": [{"revid": 9, "slots": {"main": {"content": "# [[நிறம்]]"}}}],
    }
    query = {
        "redirects": [{"from": "color", "to": "colour"}],
        "pages": [page, {"title": "zzzz", "missing": True}],
    }
    replies = [
        httpx.Response(429, headers={"Retry-After": "12"}),
        httpx.Response(200, json={"query": query}),
    ]
    waits = []
    wiki = Wiktionary(transport=httpx.MockTransport(lambda _: replies.pop(0)), sleep=waits.append)
    [[color, missing]] = wiki.pages(["color", "zzzz"])
    assert 12 in waits
    assert (color.requested, color.title, color.revision_id) == ("color", "colour", 9)
    assert missing.page_id is None
