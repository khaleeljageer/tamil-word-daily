# Operations

Run commands from the project folder: `uv run tamil-word <command>` (or `.venv/bin/tamil-word <command>`).

## Every day: nothing

The Pi posts at 08:00. At 08:20 it backs up the database and checks the day. If something is wrong you get a
WhatsApp message from yourself starting with ⚠️. No message means all is well.

With power saving on, the Pi wakes at 07:45 and shuts down at 08:30 if the day went well. To reach it
at another time, replug its power. To keep it on for maintenance:

```bash
touch data/stay-on      # stays on until you remove it
rm data/stay-on         # back to normal; it shuts down at the next 08:30
```

Being logged in over SSH at 08:30 also keeps it on that day.

## Every week: look at the next words

```bash
uv run tamil-word upcoming --count 7
uv run tamil-word reject duke empire --reason "not useful"
```

To ban a word for good, add it to `config/blocklist.txt`. It takes effect at the next run.

## Commands

| Command | What it does |
|---|---|
| `status` | Channel, live posting on or off, login, today's state, words left |
| `history [--count N]` | Recent days |
| `upcoming [--count N]` | Next words in the queue |
| `reject WORD...` | Remove words from the queue |
| `skip [--date YYYY-MM-DD]` | Post nothing on that day (default today) |
| `unskip [--date YYYY-MM-DD]` | Undo `skip` |
| `preview` | Today's post; sends and saves nothing |
| `publish [--live]` | Post today's word; without `--live` it is a preview. `--live` also needs `DRY_RUN=false` |
| `resolve --published` / `--not-published` `[--date]` | Record what you saw in the channel after an uncertain post |
| `check [--test-alert]` | Look for problems and alert on WhatsApp |
| `backup` | Save a verified copy of the database (keeps 14 days) |
| `restore FILE --yes` | Replace the database with a backup; the current one is saved first |
| `export FILE.csv` or `FILE.json` | Export the publishing history |
| `fetch [--limit N]` | Cache Wiktionary pages of the N most common English words |
| `refill` | Add newly fetched words to the queue |
| `review [--count N]` | Write a random sample to `data/review.csv` for a Tamil reader |
| `auth` / `channels` / `post-test` | WhatsApp login, channel list, test post |
| `validate` | Check the settings |
| `wake [--minutes N]` | Set the RTC wake alarm for the next morning, or N minutes from now (root) |
| `can-sleep` | Exit 1 unless today's post is done and `POWER_SAVING=true` |
| `power-off [--dry-run]` | Set the wake alarm, read it back, shut down; stays on if something looks off (root) |

## Logs

```bash
journalctl -u tamil-word --since today          # posting
journalctl -u tamil-word-check --since today    # backup and check
journalctl -u tamil-word-power -u tamil-word-wake -b -1   # last shutdown and its alarm
journalctl --list-boots | tail                  # one boot per morning with power saving
systemctl list-timers 'tamil-word*'             # next runs
```

## Post states

| State | Meaning | What happens next |
|---|---|---|
| `PUBLISHED` | Posted | Nothing more that day |
| `SKIPPED` | You chose no post | Nothing that day; the word stays in the queue |
| `FAILED` | Certainly not posted | Retried by the next run, up to `RETRY_COUNT` (3) times a day |
| `PROCESSING` | A run is sending, or died while sending | The next run treats it as `UNKNOWN` |
| `UNKNOWN` | Might have been posted | The next run reads the channel: found → `PUBLISHED`; certainly missing → retried; can't tell → you decide |

## Troubleshooting

**Alert: "not posted: no attempt was made".** The timer did not run, or the Pi was off at 08:00.
Check `systemctl list-timers 'tamil-word*'` and `journalctl -u tamil-word`. The Pi never posts late on its own.
To post today anyway: `uv run tamil-word publish --live`.

**Alert: "UNKNOWN" or "may or may not have gone out".** Look at the channel. Then run
`uv run tamil-word resolve --published` if today's word is there, or `--not-published` if not, and
`publish --live` if you still want it today. The automatic check cannot decide while any of the last 20 posts comes
back without text, which happens for deleted posts.

**"The saved login is no longer valid" or "logged this device out".** The linked device was removed or expired.
Run `uv run tamil-word auth` again. The alert cannot reach you in this state, so look at the logs if the channel
goes quiet.

**"Another publishing run is in progress".** Wait a minute. If it persists, check `systemctl status tamil-word`.

**"FAILED after 3 retries".** Usually no internet or WhatsApp is down. Today is over; tomorrow is a new day.
To try once more today, run `publish --live` by hand.

**"Only N words are left in the queue".** Run `fetch --limit 10000`, then `refill`.

**"The newest database backup is N days old".** Run `uv run tamil-word backup` and read the error.

**A wrong or unsuitable word was posted.** Delete it in WhatsApp. Add the word to `config/blocklist.txt`,
and fix the entry on Tamil Wiktionary if it is wrong there.

**Restore after damage.**
```bash
sudo systemctl stop tamil-word.timer tamil-word-check.timer
uv run tamil-word restore data/backups/vocabulary-YYYY-MM-DD.db --yes
sudo systemctl start tamil-word.timer tamil-word-check.timer
```
Posts made after that backup are missing from the restored history. Add them with `resolve` or `skip` if needed.

**Wiktionary "HTTP 429".** Too many requests. The client waits and retries by itself. Setting
`WIKIMEDIA_CONTACT` raises the limit.

**The Pi did not wake up (no post, no alert).** Replug the power. Then look at
`journalctl -u tamil-word-power -b -1` for the alarm it set. If wake-up keeps failing, set `POWER_SAVING=false`:
the Pi then stays on.

**It never shuts down.** `journalctl -u tamil-word-power --since today` says why: day not done, an SSH login,
`data/stay-on`, or a clock problem.
