# Architecture

## Overview

```
weekly or once:  fetch ──► pages (cache) ──► extract + filter ──► refill ──► vocabulary (queue)
daily 08:00:     timer ──► publish ──► lock ──► today's row? ──► choose word ──► render ──► worker ──► WhatsApp
daily 08:20:     timer ──► backup ──► check ──► (problem?) ──► worker ──► message to yourself
```

| Module | Responsibility |
|---|---|
| `wiktionary.py` | Read-only MediaWiki client: 50 titles per request, redirects, rate limits, `Retry-After` |
| `harvest.py` | Looks up the most common English words (wordfreq) and caches their pages |
| `extract.py` | Pulls Tamil equivalents out of wikitext. Strict: skips anything doubtful; never generates text |
| `vocabulary.py` | Chooses publishable words: first meaning is a wiki link, not blocklisted, one per page |
| `wordqueue.py` | The queue: random but fixed order, normalisation, validation, rejecting |
| `message.py` + `templates/daily.txt` | The post text |
| `service.py` | The daily workflow and its states |
| `publishers.py` | Runs WhatsApp jobs in a child process and interprets the result |
| `worker.py` | The child process: send, check the channel, or message yourself |
| `whatsapp.py` | neonize wrapper: connect, list channels, pick the exact channel, read recent posts |
| `backup.py`, `health.py` | Verified backups; the 08:20 check |
| `config.py` | Settings from environment variables and `.env`, validated at start |
| `cli.py` | All commands |

## Choices and reasons

**Python + uv instead of Node.js.** Project requirement. `uv.lock` pins every version.

**neonize instead of WhatsApp-web.js and Chromium.** neonize binds the Go library whatsmeow, which speaks the
WhatsApp protocol directly: no browser, little memory, and a start-up of seconds. Posting to a channel was proven on
the Pi before anything else was built. Browser automation (Playwright) remains the fallback.

**systemd + uv instead of Docker.** Without Chromium there was little left to contain. Docker was not installed on
the Pi. systemd gives the schedule, logs, and a sandbox: the services run as a normal user and can write only `data/`.

**Common words first, instead of browsing categories.** A random entry from the large categories is usually
obscure (*octophobia*). Looking up the most frequent English words directly found pages for 87% of them.

**Only entries whose first meaning is a wiki link.** In a sample, these were nearly always right, while unlinked
entries included descriptions and wrong senses. This leaves about 2,050 words from the 5,437 checked.

**A local queue instead of fetching at 08:00.** A Wiktionary outage does not stop the post, and you can see and
change the next words in advance.

**Never post twice.** `history` has one row per channel and day (`UNIQUE (channel_id, publishing_date)`). The row is
committed as `PROCESSING` before sending, so a crash or power cut leaves evidence. An uncertain post is settled by
reading the channel. "Not found" is trusted only if every recent post could be read, because WhatsApp returns
some posts (deleted ones at least) without text.

**A child process for WhatsApp.** neonize has had Go panics that kill the whole process. In a child, the parent
survives and knows whether sending had started (`attempting` is reported just before `send_message`).

**SQLite in WAL mode, `synchronous=FULL`.** Survives power loss. Backups use SQLite's online backup API, are
converted to a single file, and are integrity-checked before they replace anything.

**Power saving by the Pi 5 RTC, failing towards "on".** A Pi that is off cannot be reached, so every doubt keeps
it on: the day not posted, an SSH login, a `stay-on` file, unsynchronised or disagreeing clocks. The wake alarm is
read back from the hardware before shutting down and set again at every boot. Only `power-off` and `wake` run as
root; the decision that needs the database (`can-sleep`) runs as the app user, so root never opens it.

**Alerts by WhatsApp to yourself.** Free, and you already read WhatsApp. Limitation: if the WhatsApp login itself
is lost, the alert cannot be delivered; the logs still show it.

## Data model (`data/vocabulary.db`)

`pages`: cached wikitext per requested word (title after redirects, page ID, revision ID).

`vocabulary`: the queue. `normalized_word` and `source_page_id` are unique. `tamil_equivalents` is JSON.
`status` is `ready`, `published` or `rejected` (with `reason`). `position` is a random number fixing the order.

`history`: one row per channel and day. `status` is one of `PENDING`, `PROCESSING`, `PUBLISHED`, `FAILED`,
`UNKNOWN`, `SKIPPED`, with `retry_count`, `message_id`, `error_message` and timestamps. A skipped day only borrows a
word as a placeholder; that word stays in the queue.

## Testing

`uv run pytest` runs 100 tests in about two seconds, with no network or WhatsApp. They cover extraction, the client's
rate-limit handling, the queue, every publishing state, a process killed mid-send, the worker protocol (with fake
workers that crash, hang or succeed), backups and restore, the health check, settings, and command wiring.
Live behaviour was checked by hand on the Pi: posting, reboot, reading posts back, the sandboxed services, and the
alert.
