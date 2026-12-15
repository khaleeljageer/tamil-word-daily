"""Read-only Tamil Wiktionary client that stays inside Wikimedia's rate limits."""

import time
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import batched

import httpx

API = "https://ta.wiktionary.org/w/api.php"
BATCH = 50  # most titles the API accepts in one request


@dataclass(frozen=True)
class Page:
    requested: str
    title: str
    page_id: int | None = None
    revision_id: int | None = None
    wikitext: str | None = None


class Wiktionary:
    def __init__(self, contact: str | None = None, *, transport=None, sleep=time.sleep) -> None:
        # Wikimedia allows 10 requests/min without contact details, 200 with them.
        self._interval = 1.0 if contact else 7.0
        self._sleep = sleep
        self._last = float("-inf")
        agent = f"tamil-word/0.1 ({contact})" if contact else "tamil-word/0.1"
        self._http = httpx.Client(headers={"User-Agent": agent}, timeout=30, transport=transport)

    def _get(self, params: dict, attempts: int = 5) -> dict:
        for attempt in range(attempts):
            wait = self._last + self._interval - time.monotonic()
            if wait > 0:
                self._sleep(wait)
            self._last = time.monotonic()
            try:
                response = self._http.get(API, params=params)
            except httpx.TransportError:
                if attempt == attempts - 1:
                    raise
                self._sleep(5 * 2**attempt)
                continue
            if response.status_code in (429, 503) and attempt < attempts - 1:
                retry_after = response.headers.get("Retry-After", "")
                self._sleep(int(retry_after) if retry_after.isdigit() else 5 * 2**attempt)
                continue
            response.raise_for_status()
            data = response.json()
            if "error" in data:
                raise RuntimeError(f"Wiktionary API error: {data['error'].get('info')}")
            return data
        raise AssertionError("unreachable")

    def pages(self, words: list[str]) -> Iterator[list[Page]]:
        """Yield one list of pages per request, so callers can save as they go."""
        for batch in batched(words, BATCH):
            query = self._get(
                {
                    "action": "query",
                    "format": "json",
                    "formatversion": 2,
                    "prop": "revisions",
                    "rvprop": "ids|content",
                    "rvslots": "main",
                    "redirects": 1,
                    "titles": "|".join(batch),
                }
            )["query"]
            renamed = {
                r["from"]: r["to"] for k in ("normalized", "redirects") for r in query.get(k, [])
            }
            found = {p["title"]: p for p in query.get("pages", [])}
            result = []
            for word in batch:
                title = word
                for _ in range(3):  # normalisation, then at most a double redirect
                    title = renamed.get(title, title)
                page = found.get(title, {})
                if not page.get("revisions"):
                    result.append(Page(word, title))
                    continue
                revision = page["revisions"][0]
                result.append(
                    Page(
                        word,
                        title,
                        page["pageid"],
                        revision["revid"],
                        revision["slots"]["main"]["content"],
                    )
                )
            yield result
