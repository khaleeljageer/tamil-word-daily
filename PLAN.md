# தினம் ஒரு தமிழ்ச்சொல்: feasibility and plan

> Requirements now live in `docs/Tamil_Word_Daily_SRS_v2.0.docx`; this file keeps the feasibility study and progress log.

Based on `Tamil_Word_Daily_SRS_v1.0.docx`, changed from Node.js to Python + uv. Checked 2026-12-14.

## Verdict

Feasible. One thing is still unproven: **sending a text post to a WhatsApp Channel from Python**.
(Update 2026-12-15: this now works from the laptop; see Phases.)

| Area | Status | Evidence |
|---|---|---|
| Word supply | Proven | 34,045 Sorkuvai, 34,403 TIPA, 79,536 noun and 3,180 verb entries (these overlap) |
| Tamil extraction | Works for the best source | See the sample below |
| Word usefulness | Needs a filter | Random picks include *octophobia*, *ectoenzyme*, *emerods* |
| WhatsApp library | Likely, unproven | `neonize` 0.12.4 has an ARM64 wheel, loads on x86-64 Python 3.13, and can list and read channels. No live send tested |
| WhatsApp account | Accepted risk | The terms prohibit auto-messaging and unauthorised automation; the account can be suspended |
| Raspberry Pi | Suitable | Pi 5, 8 GB, 51 GB free, Debian 13, Python 3.13, clock synced, IST |
| RTC wake | Supported, untested | Wake alarm interface present; one EEPROM setting must change |

### Extraction sample

Rough extractor, 50 entries per category. "Clean" means a short Tamil term with no Latin text or brackets.
It does not mean a person has checked the translation.

| Category | Any Tamil found | Clean |
|---|---|---|
| ஆங்கிலம்-சொற்குவையின் சொற்கள் | 50 | 50 |
| ஆங்கிலம்-த.இ.ப.அகரமுதலியின் சொற்கள் | 46 | 37 |
| ஆங்கிலம்-வினைச்சொற்கள் | 44 | 35 |
| ஆங்கிலம்-பெயர்ச்சொற்கள் | 35 | 30 |

Failures seen: example sentences taken as meanings, subject labels left in (`பொறியியல்.`), reference links,
and "plural of" entries. `Basic English` holds only 7 pages, so it is not a usable source.

## Changes to the SRS

| SRS | Change | Reason |
|---|---|---|
| Node.js, npm | Python 3.13, uv, `uv.lock` | Your requirement |
| WhatsApp-web.js + Chromium | `neonize` (binding to the Go library whatsmeow) | No browser; lighter and faster to start |
| Cheerio on HTML | `mwparserfromhell` on wikitext | Meanings are numbered `#` lines in wikitext |
| Docker Compose | uv + systemd directly | Chromium was the main reason for Docker; Docker is not installed on the Pi |
| Fetch a random word each morning | Keep a validated local queue of 60+ words | A Wiktionary outage at 08:00 no longer matters |
| Six categories | Start with Sorkuvai, then TIPA | Cleanest results |
| Prefer common words (Should) | Must, using an English frequency list | Without it most words are obscure |
| No manual approval | Optional review of the queue, weekly | Structural checks cannot catch a wrong translation |
| Set the alarm after publishing | Also set it at every boot | A power cut or crash must not lose the next wake-up |
| `CATCHUP_MINUTES=10` | 15 | Matches the SRS's own 08:15 deadline |
| Message shows source only | Add `CC BY-SA 4.0` | The wiki's licence; FR-043 requires it |

## Design

```
refill (weekly)   Wiktionary -> extract -> validate -> frequency filter -> SQLite queue
publish (daily)   lock -> already posted today? -> take word -> format -> send -> record
power   (root)    set next alarm -> read it back -> shut down only if correct
```

```
pyproject.toml  uv.lock  .env.example
src/tamil_word/
  cli.py  config.py  db.py  wiktionary.py  extract.py  validate.py
  select.py  message.py  service.py  publishers/{base,dryrun,whatsapp}.py
templates/daily.txt   config/{categories,blocklist}.toml
systemd/   scripts/power.sh   tests/{fixtures,unit,integration}
```

Dependencies: `neonize`, `httpx`, `mwparserfromhell`, `pydantic-settings`, `typer`, a frequency list
(candidate: `wordfreq`); `pytest` and `ruff` for development. SQLite is in the standard library.

Rules that matter most:

1. **Never post twice.** One row per channel and date. Commit `PROCESSING` before sending. If the process dies
   or times out, the row becomes `UNKNOWN` and is never resent automatically.
2. **Resolve `UNKNOWN` by reading the channel** and looking for that day's text.
3. **Run the WhatsApp send in a child process.** neonize has had Go panics that Python cannot catch,
   including one in reading channel messages (fix merged August 2026).
4. **Wiktionary limits.** 10 requests/min without contact details in the User-Agent, 200 with them. I hit HTTP 429
   while sampling. Send contact details, fetch 50 pages per request, obey `Retry-After`.
5. **Least privilege.** The app runs as a normal user. Only the small power unit runs as root.
6. **Safe shutdown.** Stay on if the alarm check fails, a maintenance flag exists, or someone is logged in.

## Phases

Estimates are working days.

| # | Work | Done when | Days |
|---|---|---|---|
| 0 | WhatsApp test: spare number, private test channel, QR login, one text post, reboot, second post | Both posts appear without a second QR scan | 0.5-1 |
| 1 | Wiktionary client, extractor, frequency filter | 100 entries checked by a Tamil reader; at least 365 usable common words counted | 2-3 |
| 2 | SQLite, queue, message template, CLI with dry run | `preview` and `publish --dry-run` work; a second run the same day is skipped | 2 |
| 3 | WhatsApp publisher, crash and `UNKNOWN` handling | Killing the process mid-send never causes a second post | 1-2 |
| 4 | Install on the Pi, systemd timer, **Pi always on** | 7 unattended days | 1 + 7 waiting |
| 5 | RTC wake and shutdown | 10-minute wake test passes, then 7 unattended cycles | 1 + 7 waiting |
| 6 | Docs, backup, licence, release | A clean install works from the README | 1 |

**Decided 2026-12-15: use neonize.** The Phase 0 tool is built (`uv run tamil-word auth`, `channels`, `post-test`).
On 2026-12-15 two posts to `TamilWord-Daily` were accepted and read back, the second without a new QR scan.
The Pi (`~/tamil-word`, own linked-device login) posted before and after a reboot on 2026-12-15 with no new QR scan.
**Phase 0 passed.**

**Phase 1 status:** 5,437 common English words looked up; 2,053 pass the strict filter (first meaning is a wiki
link, not blocklisted). `data/review.csv` holds 100 for a Tamil reader to check. Commands: `fetch`, `review`.
**Phase 2 status (2026-12-15): done.** Word queue with a fixed random order, one post per channel per day
(enforced by the database), PROCESSING committed before sending, UNKNOWN never resent, a run lock, validation,
`templates/daily.txt`, settings from `.env` with `DRY_RUN=true` by default. 37 tests pass on the laptop and the Pi.
Commands: `refill`, `upcoming`, `reject`, `preview`, `publish [--live]`, `resolve`, `history`, `export`, `status`,
`validate`. Still for Phase 3: send from a child process, and check the channel automatically instead of `resolve`.
**Phase 3 status (2026-12-15): done.** Each WhatsApp job runs in a child process
(`tamil_word.worker`); a crash before sending is a safe failure, a crash after starting to send is uncertain.
Uncertain posts are settled on the next run by reading the last 20 channel posts. "Not found" is trusted only if
every post could be read: the Pi got the 4 test posts back with empty content, so a check now stops and asks.
49 tests pass on the laptop and the Pi. A live post through the worker was found by a separate check.
Until 20 newer posts push the 4 empty test posts out, a "not found" result will stop and ask instead.
The laptop's WhatsApp login was logged out on 2026-12-15; the Pi's still works.
**Phase 4 status (2026-12-15): live, always-on week started.** `systemd/tamil-word.timer` runs
`publish --live` at 08:00, 08:05, 08:10 and 08:15 IST (later runs do nothing once posted; no catch-up if the Pi was
off). The service runs as `admin`, can write only `data/`, and waits for network and clock sync. Installed with
`sudo scripts/install-systemd.sh`. `.env` on the Pi has `DRY_RUN=false`. 2026-12-15 was skipped with the new
`skip` command; the skip was then removed, so the first real post is 2026-12-15 08:00 (*Empire*). Pass mark:
7 posts in a row, 15-21 December. New `unskip` command.
**Phase 4 passed (2026-12-21): 7 of 7 posts on time**, 15-21 December, no retries, every 08:20 check "All
fine", including after an unplanned reboot on 19 December.
**Phase 5 status (2026-12-21): live, power-saving week started.** EEPROM now `POWER_OFF_ON_HALT=1`,
`WAKE_ON_GPIO=0`. 10-minute wake test passed: off at 08:24, back at 08:33:33 for an 08:33:24 alarm. New commands
`wake`, `can-sleep`, `power-off`; `tamil-word-power.timer` at 08:30, `tamil-word-wake.service` at every boot;
`POWER_SAVING=true`, `WAKE_TIME=07:45`. The journal is now persistent (Raspberry Pi OS keeps it in memory by
default, which would erase the evidence at every shutdown). First unattended cycle: off 21 Dec 08:36, wake
22 Dec 07:45. Pass mark: 7 cycles in a row, 22-28 December.
**Alert and backup (2026-12-15): done, live-tested.** `tamil-word-check.timer` at 08:20 IST (and at boot if
missed) runs `backup` (verified copy, 14 kept) then `check`, which messages the owner's own WhatsApp chat if today's
post is not PUBLISHED/SKIPPED, the backup is over a day old, or fewer than 30 words remain. `restore` added.
**Documentation (2026-12-15):** README.md, docs/INSTALLATION.md, docs/OPERATIONS.md, docs/ARCHITECTURE.md,
THIRD_PARTY_NOTICES.md, LICENSE (GPL-3.0-or-later), and docs/Tamil_Word_Daily_SRS_v2.0.docx, which replaces v1.0.
Known gap: place and other proper names (*europe*) can reach the queue; use `upcoming` and `reject` for now.

The approach changed from browsing categories to looking up common words directly, and the extractor uses plain
regular expressions instead of `mwparserfromhell`.

If Phase 0 fails: use Playwright to drive WhatsApp Web, or try whatsmeow directly through a small Go helper, or whatsapp-web.js as a sidecar (breaks
Python-only), or post to a Telegram Channel through its official bot API. Phases 1 and 2 stay the same either way.

## Raspberry Pi changes needed (none made yet)

- Install uv.
- EEPROM: change `POWER_OFF_ON_HALT=0` to `1` and add `WAKE_ON_GPIO=0` (Phase 5). Some HATs dislike this setting.
- No RTC battery was detected (reads 0 V). Fine while mains stays connected; after a power cut the Pi takes the
  time from the internet.
- The Pi uses Wi-Fi, so wait for network and clock sync before publishing.
- With shutdown enabled, the Pi is off about 23.5 hours a day and cannot host anything else.

## Main risks

| Risk | Response |
|---|---|
| WhatsApp suspends the account | Spare number; one post a day; add a second channel admin so the channel is not lost |
| WhatsApp protocol change breaks neonize | Pinned version, replaceable publisher, alert on failure |
| Wrong or odd translation goes public | Best category first, 100-entry check, weekly queue review, blocklist |
| Linked session expires | Detect it, skip the day, alert; needs a new QR scan |

## Sources

- https://pypi.org/project/neonize/ and https://github.com/krypton-byte/neonize
- https://www.raspberrypi.com/documentation/computers/raspberry-pi.html (Real Time Clock)
- https://www.mediawiki.org/wiki/Wikimedia_APIs/Rate_limits
- https://www.whatsapp.com/legal/terms-of-service
