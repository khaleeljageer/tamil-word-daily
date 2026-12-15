# Installation on a Raspberry Pi

Tested on a Raspberry Pi 5 (8 GB) with Raspberry Pi OS based on Debian 13 (trixie), 64-bit, Python 3.13.
Any 64-bit Linux with systemd should work. Commands assume the user `admin` and the folder `~/tamil-word`.

## 1. Before you start

- A **spare WhatsApp number** on a phone. It must be an **owner or admin** of the channel.
- The Pi on the internet, with its time zone set: `sudo timedatectl set-timezone Asia/Kolkata`.
- `ffmpeg` installed (`sudo apt install ffmpeg`); the WhatsApp library warns without it.

## 2. Install uv and the project

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh     # installs to ~/.local/bin
git clone <repository-url> ~/tamil-word             # or copy the folder
cd ~/tamil-word
~/.local/bin/uv sync --frozen                        # exact versions from uv.lock
~/.local/bin/uv run pytest -q                        # all tests should pass
```

## 3. Link WhatsApp

```bash
uv run tamil-word auth
```

On the phone: **WhatsApp > Linked devices > Link a device**, and scan the code. Wait for "Login saved".
Use a wide terminal window, or the code looks garbled. Each computer needs its own link; never copy
`data/session/` between machines.

```bash
uv run tamil-word channels
```

This lists your channels. Copy the ID of yours (it ends in `@newsletter`) and check that it says **can post**.

## 4. Settings

```bash
cp .env.example .env
chmod 600 .env
```

Set at least `WHATSAPP_CHANNEL_ID`. Keep `DRY_RUN=true` for now. All settings are described in `.env.example`.
Environment variables override `.env`.

## 5. Words

```bash
uv run tamil-word fetch     # about 15 minutes without WIKIMEDIA_CONTACT; 1-2 minutes with it
uv run tamil-word refill
uv run tamil-word upcoming --count 14
uv run tamil-word preview
```

`WIKIMEDIA_CONTACT` (a URL or email) is sent to Wikimedia as required by their policy. Without it, requests are
limited to 10 a minute.

## 6. Check a real post

```bash
uv run tamil-word post-test --channel <id>          # preview
uv run tamil-word post-test --channel <id> --send   # posts a test message; delete it afterwards
```

## 7. Turn on the daily schedule

Mark days you do not want a post first (for example today, if it is before 08:00):

```bash
uv run tamil-word skip
```

Then set `DRY_RUN=false` in `.env` and install the timers:

```bash
sudo scripts/install-systemd.sh
uv run tamil-word check --test-alert     # you should get a WhatsApp message from yourself
```

This installs four units from `systemd/`:

| Unit | When | What |
|---|---|---|
| `tamil-word.timer` / `.service` | 08:00, 08:05, 08:10, 08:15 IST | `publish --live` (later runs do nothing once posted) |
| `tamil-word-check.timer` / `.service` | 08:20 IST, or at boot if missed | `backup`, then `check` (alerts you if needed) |

The services run as your user and can write only `data/`. The script also enables
`systemd-time-wait-sync`, so nothing runs before the clock is set from the internet.

## 8. Copy backups off the Pi

The daily backups in `data/backups/` are on the same SD card. Copy them elsewhere now and then, from another
computer:

```bash
scp -r admin@<pi-address>:tamil-word/data/backups ./tamil-word-backups
```

The WhatsApp login is deliberately not backed up: after a new SD card, link the device again (step 3).

## Updating

```bash
cd ~/tamil-word
git pull            # or copy the new files, keeping data/ and .env
uv sync --frozen
uv run pytest -q
sudo scripts/install-systemd.sh   # only if files in systemd/ changed
```
