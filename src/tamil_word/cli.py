"""Command line for the Tamil word publisher."""

import argparse
import csv
import json
import os
import subprocess
import sys
import time
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from tamil_word import backup as backups
from tamil_word import db, harvest, health, power, service, vocabulary, whatsapp, wordqueue
from tamil_word.config import ConfigError, Settings
from tamil_word.publishers import PublishUncertain, WhatsAppPublisher
from tamil_word.wiktionary import Wiktionary

LOCK = Path("data/publish.lock")


# --- WhatsApp -------------------------------------------------------------------------------


def auth(settings: Settings, args: argparse.Namespace) -> None:
    print("On the phone: WhatsApp > Linked devices > Link a device, then scan.", flush=True)

    def settle(_client) -> None:
        print("Logged in. Waiting 20 seconds for the first sync...", flush=True)
        time.sleep(20)

    whatsapp.run_session(settings.session, settle, timeout=180, allow_qr=True)
    print("Login saved. Next: uv run tamil-word channels")


def channels(settings: Settings, args: argparse.Namespace) -> None:
    found = whatsapp.run_session(settings.session, whatsapp.list_channels, timeout=60)
    if not found:
        print("No channels found on this account.")
    for channel in found:
        mark = "can post" if channel.can_post else "read only"
        print(f"{channel.id}\t{mark}\t{channel.role}\t{channel.name}")


def post_test(settings: Settings, args: argparse.Namespace) -> None:
    stamp = datetime.now(settings.timezone)
    text = f"*{settings.heading}*\n\nசோதனை / test {stamp:%Y-%m-%d %H:%M:%S}"

    def send(client) -> None:
        channel = whatsapp.pick_channel(whatsapp.list_channels(client), args.channel)
        print(f"Channel: {channel.name} ({channel.id})\n\n{text}\n", flush=True)
        if not args.send:
            print("Preview only. Add --send to post it.")
            return
        response = client.send_message(channel.jid, text)
        # Report before reading back: the read can fail without undoing the post.
        print(f"WhatsApp accepted the post. ID {response.ID}", flush=True)
        time.sleep(5)
        seen = text in whatsapp.recent_texts(client, channel)
        print("Read back from the channel: " + ("found" if seen else "NOT FOUND, check the phone"))

    whatsapp.run_session(settings.session, send, timeout=60)


# --- Vocabulary -----------------------------------------------------------------------------


def fetch(settings: Settings, args: argparse.Namespace) -> None:
    wiki = Wiktionary(settings.wikimedia_contact)
    harvest.harvest(db.connect(settings.database), wiki, args.limit)
    print("Next: uv run tamil-word refill")


def refill(settings: Settings, args: argparse.Namespace) -> None:
    database = db.connect(settings.database)
    added = wordqueue.refill(database, vocabulary.publishable(database))
    print(f"Added {added} words. Queue: {wordqueue.counts(database)}")


def review(settings: Settings, args: argparse.Namespace) -> None:
    """Write a random sample for a Tamil reader to mark."""
    words = vocabulary.publishable(db.connect(settings.database))
    sample = vocabulary.sample(words, args.count)
    # utf-8-sig so that spreadsheet programs recognise the Tamil text
    with args.output.open("w", newline="", encoding="utf-8-sig") as file:
        rows = csv.writer(file)
        rows.writerow(["english", "tamil", "ok (y/n)", "comment", "source"])
        rows.writerows([w.english, "; ".join(w.tamil), "", "", w.url] for w in sample)
    print(f"{len(words)} words ready. Wrote {len(sample)} to {args.output}")


def upcoming(settings: Settings, args: argparse.Namespace) -> None:
    for word in wordqueue.upcoming(db.connect(settings.database), args.count):
        print(f"{word.english}\t{'; '.join(word.tamil[: settings.max_equivalents])}")


def reject(settings: Settings, args: argparse.Namespace) -> None:
    database = db.connect(settings.database)
    for english in args.words:
        done = wordqueue.reject_word(database, english, args.reason)
        print(f"{english}: {'rejected' if done else 'not waiting in the queue'}")


# --- Publishing -----------------------------------------------------------------------------


def today(settings: Settings) -> date:
    return datetime.now(settings.timezone).date()


def preview(settings: Settings, args: argparse.Namespace) -> None:
    args.live = False
    publish(settings, args)


def publish(settings: Settings, args: argparse.Namespace) -> None:
    dry_run = not args.live
    if args.live and settings.dry_run:
        raise ConfigError("DRY_RUN is true. Set DRY_RUN=false in .env to allow live posting.")
    with service.single_run(LOCK):
        result = service.publish(
            db.connect(settings.database),
            settings,
            WhatsAppPublisher(settings.session),
            today=today(settings),
            blocked=vocabulary.read_blocklist(),
            dry_run=dry_run,
        )
    notes = {
        "PREVIEW": "Preview only; nothing was posted or saved.",
        "PUBLISHED": "Posted.",
        "ALREADY_DONE": "Already posted today; nothing to do.",
        "SKIPPED": "Today is marked as skipped; nothing will be posted.",
        "FAILED": "Posting failed; it is safe to run again.",
        "GAVE_UP": "Posting failed too many times today; giving up until tomorrow.",
        "FOUND": "An earlier uncertain post was found in the channel; recorded as posted.",
        "UNCERTAIN": "Preview only. Today's post may already be out; the next live run checks.",
    }
    print(f"{result.text}\n\n{notes[result.status]}".strip())
    if result.status in ("FAILED", "GAVE_UP"):
        sys.exit(1)


def resolve(settings: Settings, args: argparse.Namespace) -> None:
    day = date.fromisoformat(args.date) if args.date else today(settings)
    status = service.resolve(
        db.connect(settings.database), settings.require_channel(), day, published=args.published
    )
    print(f"{day}: recorded as {status}")


def skip(settings: Settings, args: argparse.Namespace) -> None:
    day = date.fromisoformat(args.date) if args.date else today(settings)
    service.skip(db.connect(settings.database), settings.require_channel(), day)
    print(f"{day}: nothing will be posted.")


def unskip(settings: Settings, args: argparse.Namespace) -> None:
    day = date.fromisoformat(args.date) if args.date else today(settings)
    with service.single_run(LOCK):
        service.unskip(db.connect(settings.database), settings.require_channel(), day)
    print(f"{day}: will be posted as normal.")


HISTORY = (
    "SELECT h.publishing_date, v.english_word, v.tamil_equivalents, h.status, h.retry_count,"
    " h.message_id, h.error_message, h.published_at, v.source_url"
    " FROM history h JOIN vocabulary v ON v.id = h.vocabulary_id"
    " ORDER BY h.publishing_date DESC"
)


def history(settings: Settings, args: argparse.Namespace) -> None:
    rows = db.connect(settings.database).execute(HISTORY + " LIMIT ?", (args.count,))
    for row in rows:
        if row["status"] == "SKIPPED":
            print(f"{row['publishing_date']}\tSKIPPED")
            continue
        tamil = "; ".join(json.loads(row["tamil_equivalents"]))
        print(f"{row['publishing_date']}\t{row['status']}\t{row['english_word']}\t{tamil}")


def export(settings: Settings, args: argparse.Namespace) -> None:
    rows = [dict(r) for r in db.connect(settings.database).execute(HISTORY)]
    for row in rows:
        row["tamil_equivalents"] = json.loads(row["tamil_equivalents"])
    with args.output.open("w", newline="", encoding="utf-8-sig") as file:
        if args.output.suffix == ".json":
            json.dump(rows, file, ensure_ascii=False, indent=2)
        else:
            writer = csv.DictWriter(file, fieldnames=rows[0].keys() if rows else ["empty"])
            writer.writeheader()
            for row in rows:
                writer.writerow(row | {"tamil_equivalents": "; ".join(row["tamil_equivalents"])})
    print(f"Wrote {len(rows)} rows to {args.output}")


def status(settings: Settings, args: argparse.Namespace) -> None:
    database = db.connect(settings.database)
    row = database.execute(
        "SELECT status FROM history WHERE channel_id = ? AND publishing_date = ?",
        (settings.channel_id, today(settings).isoformat()),
    ).fetchone()
    queue = wordqueue.counts(database)
    print(f"Channel:      {settings.channel_id or 'not set (WHATSAPP_CHANNEL_ID)'}")
    print(f"Live posting: {'off (DRY_RUN=true)' if settings.dry_run else 'ON'}")
    print(f"Logged in:    {'yes' if settings.session.exists() else 'no'}")
    print(f"Today:        {row['status'] if row else 'not posted'}")
    print(f"Power saving: {_power_line(settings)}")
    print(
        f"Words ready:  {queue.get('ready', 0)} (published {queue.get('published', 0)},"
        f" rejected {queue.get('rejected', 0)})"
    )


def _power_line(settings: Settings) -> str:
    if not settings.power_saving:
        return "off (always on)"
    try:
        held = (power.RTC / "wakealarm").read_text().strip()
    except OSError:
        held = ""
    alarm = (
        f"wake alarm {datetime.fromtimestamp(int(held), settings.timezone):%Y-%m-%d %H:%M}"
        if held
        else "NO wake alarm set"
    )
    stay = ", stay-on file present" if settings.stay_on_file.exists() else ""
    return f"on, wakes {settings.wake_time:%H:%M}; {alarm}{stay}"


def backup(settings: Settings, args: argparse.Namespace) -> None:
    copy = backups.backup(settings.database, settings.backups, today(settings))
    print(f"Backed up to {copy}")


def restore(settings: Settings, args: argparse.Namespace) -> None:
    if not args.yes:
        raise ConfigError(f"This replaces {settings.database} with {args.file}. Add --yes.")
    with service.single_run(LOCK):
        saved = backups.restore(args.file, settings.database, settings.backups)
    print(f"Restored {args.file}. The previous database was saved as {saved}")


def check(settings: Settings, args: argparse.Namespace) -> None:
    """Run after posting time. Alerts on WhatsApp if something needs a person."""
    day = today(settings)
    if args.test_alert:
        issues = ["This is a test of the failure alert. Nothing is wrong."]
    else:
        database = db.connect(settings.database)
        issues = health.problems(database, settings.require_channel(), day, settings.backups)
    if not issues:
        print("All fine.")
        return
    text = health.alert_text(settings.heading, day, issues)
    print(text)
    if settings.alert_whatsapp:
        try:
            WhatsAppPublisher(settings.session).notify(text)
            print("Alert sent to your own WhatsApp chat.")
        except Exception as exc:  # noqa: BLE001 - the alert itself failed: log and fail
            sys.exit(f"Error: could not send the alert either ({exc})")
    if not args.test_alert:
        sys.exit(1)


# --- Power saving (Raspberry Pi 5 RTC) ----------------------------------------------------


def wake(settings: Settings, args: argparse.Namespace) -> None:
    """Set the RTC wake alarm (root). Runs at every boot so a crash or power cut never loses it."""
    now = datetime.now(UTC)
    if args.minutes:
        when = now + timedelta(minutes=args.minutes)
    elif settings.power_saving:
        when = power.next_wake(now, settings.wake_time, settings.timezone)
    else:
        print("POWER_SAVING is off: no wake alarm set.")
        return
    power.set_alarm(when)
    print(f"Wake alarm set and read back: {when.astimezone(settings.timezone):%Y-%m-%d %H:%M %Z}")


def can_sleep(settings: Settings, args: argparse.Namespace) -> None:
    """Exit 1 unless today's work is done (app user; systemd ExecCondition)."""
    if not settings.power_saving:
        sys.exit("Staying on: POWER_SAVING is off.")
    database = db.connect(settings.database)
    if problem := power.day_problem(database, settings.require_channel(), today(settings)):
        sys.exit(f"Staying on: {problem}.")
    print("Today's work is done.")


def power_off(settings: Settings, args: argparse.Namespace) -> None:
    """Set tomorrow's wake alarm, read it back, then shut down (root)."""
    if not settings.power_saving:
        sys.exit("Staying on: POWER_SAVING is off.")
    if reasons := power.reasons_to_stay_on(settings.stay_on_file):
        print("Staying on: " + "; ".join(reasons) + ".")
        return
    when = power.next_wake(datetime.now(UTC), settings.wake_time, settings.timezone)
    if args.dry_run:
        print(
            f"Would wake at {when.astimezone(settings.timezone):%Y-%m-%d %H:%M %Z} and shut down."
        )
        return
    power.set_alarm(when)
    print(f"Wake alarm set: {when.astimezone(settings.timezone):%Y-%m-%d %H:%M %Z}. Shutting down.")
    subprocess.run(["systemctl", "poweroff"], check=True)


def validate(settings: Settings, args: argparse.Namespace) -> None:
    settings.require_channel()
    print("Configuration is valid.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="tamil-word")
    commands = parser.add_subparsers(required=True)

    def command(name: str, run, text: str) -> argparse.ArgumentParser:
        sub = commands.add_parser(name, help=text, description=text)
        sub.set_defaults(run=run)
        return sub

    command("auth", auth, "log in by QR code")
    command("channels", channels, "list channels and your role in each")
    post = command("post-test", post_test, "post a short test message")
    post.add_argument("--channel", required=True, help="exact ID shown by 'channels'")
    post.add_argument("--send", action="store_true", help="really post; otherwise preview")

    get = command("fetch", fetch, "cache Wiktionary pages of common English words")
    get.add_argument("--limit", type=int, default=6000, help="how far down the frequency list")
    command("refill", refill, "add newly fetched words to the queue")
    sample = command("review", review, "write a sample for a Tamil reader to check")
    sample.add_argument("--count", type=int, default=100)
    sample.add_argument("--output", type=Path, default=Path("data/review.csv"))
    command("upcoming", upcoming, "show the next words in the queue").add_argument(
        "--count", type=int, default=7
    )
    drop = command("reject", reject, "take words out of the queue")
    drop.add_argument("words", nargs="+")
    drop.add_argument("--reason", default="rejected by reviewer")

    command("preview", preview, "show today's post without sending or saving anything")
    live = command("publish", publish, "post today's word (preview unless --live)")
    live.add_argument("--live", action="store_true", help="really post (needs DRY_RUN=false)")
    fix = command("resolve", resolve, "record whether an uncertain post went out")
    outcome = fix.add_mutually_exclusive_group(required=True)
    outcome.add_argument("--published", action="store_true", dest="published")
    outcome.add_argument("--not-published", action="store_false", dest="published")
    fix.add_argument("--date", help="YYYY-MM-DD, default today")
    command("skip", skip, "post nothing on a day").add_argument(
        "--date", help="YYYY-MM-DD, default today"
    )
    command("unskip", unskip, "undo skip for a day").add_argument(
        "--date", help="YYYY-MM-DD, default today"
    )
    command("history", history, "show recent posts").add_argument("--count", type=int, default=14)
    out = command("export", export, "export the history as .csv or .json")
    out.add_argument("output", type=Path)
    command("status", status, "show settings and today's state")
    command("validate", validate, "check the configuration")
    command("backup", backup, "save a verified copy of the database")
    back = command("restore", restore, "replace the database with a backup")
    back.add_argument("file", type=Path)
    back.add_argument("--yes", action="store_true", help="confirm")
    watch = command("check", check, "alert on WhatsApp if today's post or backup failed")
    watch.add_argument("--test-alert", action="store_true", help="send a test alert")
    alarm = command("wake", wake, "set the RTC wake alarm (root)")
    alarm.add_argument("--minutes", type=int, help="wake this many minutes from now (testing)")
    command("can-sleep", can_sleep, "exit 1 unless today's work is done")
    off = command("power-off", power_off, "set the wake alarm, then shut down (root)")
    off.add_argument("--dry-run", action="store_true", help="only say what would happen")

    return parser


def main() -> None:
    os.umask(0o077)  # everything written holds private data
    args = build_parser().parse_args()
    try:
        args.run(Settings.load(), args)
    except (
        ConfigError,
        whatsapp.WhatsAppError,
        service.Busy,
        service.NeedsAttention,
        power.PowerError,
    ) as exc:
        sys.exit(f"Error: {exc}")
    except PublishUncertain as exc:
        sys.exit(f"Error: the post may or may not have gone out ({exc}). The next run checks.")
