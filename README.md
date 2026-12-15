# தினம் ஒரு தமிழ்ச்சொல் — Tamil Word Daily

Posts one English word and its Tamil equivalents to a WhatsApp Channel every morning at 08:00 IST.
The words come from [Tamil Wiktionary](https://ta.wiktionary.org) and are never machine-translated or invented.
It runs on a Raspberry Pi with Python and [uv](https://docs.astral.sh/uv/), with no paid services.

```
*தினம் ஒரு தமிழ்ச்சொல்*

ஆங்கிலம்: *Empire*
தமிழ்: *பேரரசு*

மூலம்: தமிழ் விக்சனரி (CC BY-SA 4.0)
https://ta.wiktionary.org/wiki/empire

#தினம்ஒருதமிழ்ச்சொல்
```

## How it works

1. **Words.** `fetch` looks up the most common English words on Tamil Wiktionary and caches the pages.
   A strict extractor keeps only entries whose first meaning is a wiki link (a sign an editor curated it),
   and `refill` puts them in a queue in random order. About 2,000 words are ready: over 5 years of posts.
2. **Posting.** A systemd timer runs `publish --live` at 08:00, with retries until 08:15. The database allows only
   one post per channel per day, and a word is never posted twice.
3. **Safety.** The day is marked *processing* before anything is sent. If a send is interrupted, the next run
   reads the channel to see whether the post went out, and never guesses.
4. **Checks.** At 08:20 the Pi backs up the database and sends you a WhatsApp message if anything is wrong.

## Quick start

```bash
git clone https://github.com/khaleeljageer/tamil-word-daily.git && cd tamil-word-daily
uv sync
uv run tamil-word auth                 # scan the QR code: WhatsApp > Linked devices
uv run tamil-word channels             # copy your channel's ID
cp .env.example .env                   # set WHATSAPP_CHANNEL_ID
uv run tamil-word fetch && uv run tamil-word refill
uv run tamil-word preview              # see today's post; nothing is sent
```

Live posting stays off until you set `DRY_RUN=false` and use `publish --live`. For the Raspberry Pi setup see
[docs/INSTALLATION.md](docs/INSTALLATION.md).

## Documentation

| Document | Contents |
|---|---|
| [docs/INSTALLATION.md](docs/INSTALLATION.md) | Setting up the Raspberry Pi from scratch |
| [docs/OPERATIONS.md](docs/OPERATIONS.md) | Daily use, every command, and troubleshooting |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Design, data model, and why it is built this way |
| [docs/Tamil_Word_Daily_SRS_v2.0.docx](docs/Tamil_Word_Daily_SRS_v2.0.docx) | Requirements (SRS), matching this implementation |
| [PLAN.md](PLAN.md) | Feasibility findings and project progress |
| [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) | Licences of the content and libraries used |

## Important

- **WhatsApp.** This uses an unofficial WhatsApp client library. WhatsApp's terms do not allow automated messaging,
  so the account can be restricted. Use a spare number, and add a second admin to the channel.
- **Content.** Wiktionary is written by volunteers. Check the queue with `upcoming` and remove words with `reject`.
- **Private files.** `data/` holds the WhatsApp login (full access to the account) and the publishing history.
  It is excluded from git; keep it that way.

## Licence

The code is licensed under the [GNU General Public License v3.0 or later](LICENSE).
The dictionary content is from Tamil Wiktionary under
[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/); every post names the source and links to the entry.
See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
