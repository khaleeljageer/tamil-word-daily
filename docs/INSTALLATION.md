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
git clone https://github.com/khaleeljageer/tamil-word-daily.git ~/tamil-word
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

This installs these units from `systemd/`:

| Unit | When | What |
|---|---|---|
| `tamil-word.timer` / `.service` | 08:00, 08:05, 08:10, 08:15 IST | `publish --live` (later runs do nothing once posted) |
| `tamil-word-check.timer` / `.service` | 08:20 IST, or at boot if missed | `backup`, then `check` (alerts you if needed) |
| `tamil-word-power.timer` / `.service` | 08:30 IST | `can-sleep`, then `power-off` (only with `POWER_SAVING=true`) |
| `tamil-word-wake.service` | Every boot | `wake`: sets the RTC alarm for the next morning |

The services run as your user and can write only `data/`. The script also enables
`systemd-time-wait-sync`, so nothing runs before the clock is set from the internet, and keeps the system logs
across shutdowns (at most 200 MB).

## 8. Power saving (optional, Raspberry Pi 5)

Run the Pi always on for a week first, to be sure posting works. Then it can stay off about 23 hours a day:
it wakes at 07:45 by its real-time clock, posts at 08:00, and shuts down at 08:30.

1. Let the Pi switch fully off when it shuts down, and allow the clock to wake it:

   ```bash
   sudo rpi-eeprom-config > /tmp/eeprom.txt
   # In /tmp/eeprom.txt set POWER_OFF_ON_HALT=1 and add WAKE_ON_GPIO=0
   sudo rpi-eeprom-config --apply /tmp/eeprom.txt
   sudo reboot
   ```

   Some HATs (add-on boards) do not work with `POWER_OFF_ON_HALT=1`.

2. Test the wake-up once. This switches the Pi off and wakes it 10 minutes later:

   ```bash
   sudo .venv/bin/tamil-word wake --minutes 10 && sudo systemctl poweroff
   ```

   If it does not come back, unplug and replug the power and leave `POWER_SAVING` off.

3. Set `POWER_SAVING=true` in `.env`, then `sudo systemctl start tamil-word-wake` and check:

   ```bash
   uv run tamil-word status                 # Power saving: on, wakes 07:45; wake alarm <tomorrow> 07:45
   sudo .venv/bin/tamil-word power-off --dry-run
   ```

The Pi stays on by itself whenever:

- today's post did not go out (so you can look at it),
- someone is logged in over SSH,
- the file `data/stay-on` exists,
- the clock is not synchronised, or the RTC and system clock disagree,
- the wake alarm cannot be set and read back.

A Pi that is off cannot do anything else, and it can only be woken by its clock or by replugging the power.
The Pi 5 RTC has no battery here: after a power cut the Pi starts when power returns, takes the time from the
internet, and sets the alarm again.

## 9. Copy backups off the Pi

The daily backups in `data/backups/` are on the same SD card. Copy them elsewhere now and then, from another
computer:

```bash
scp -r admin@<pi-address>:tamil-word/data/backups ./tamil-word-backups
```

The WhatsApp login is deliberately not backed up: after a new SD card, link the device again (step 3).

## Updating

```bash
cd ~/tamil-word
git pull
uv sync --frozen
uv run pytest -q
sudo scripts/install-systemd.sh   # only if files in systemd/ changed
```
