"""Power saving with the Raspberry Pi 5 real-time clock: wake before posting time, sleep after.

Rules: the alarm is set and read back before every shutdown, and set again at every boot.
The Pi stays on whenever something looks wrong, because a Pi that is off cannot be fixed remotely.
"""

import sqlite3
import subprocess
import time as clock
from collections.abc import Callable
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

RTC = Path("/sys/class/rtc/rtc0")
MIN_LEAD = timedelta(minutes=10)  # never set an alarm closer than this: it could fire mid-shutdown
MAX_CLOCK_DRIFT = 60  # seconds between the RTC and the system clock


class PowerError(Exception):
    pass


def next_wake(now: datetime, wake: time, zone: ZoneInfo) -> datetime:
    """The next wake time at least MIN_LEAD after now."""
    local = now.astimezone(zone)
    candidate = datetime.combine(local.date(), wake, zone)
    while candidate - local < MIN_LEAD:
        candidate += timedelta(days=1)
    return candidate


def set_alarm(when: datetime, rtc: Path = RTC) -> None:
    """Program the RTC wake alarm and confirm the hardware holds that exact time."""
    alarm = rtc / "wakealarm"
    if not alarm.exists():
        raise PowerError(f"No RTC wake alarm at {alarm}")
    target = int(when.timestamp())
    alarm.write_text("0")  # the kernel refuses a new alarm while one is set
    alarm.write_text(str(target))
    held = alarm.read_text().strip()
    if held != str(target):
        raise PowerError(f"RTC alarm reads back {held or 'empty'}, expected {target}")


def clock_problem(rtc: Path = RTC, now: float | None = None) -> str | None:
    """Why the clocks cannot be trusted for an alarm, or None."""
    synced = subprocess.run(
        ["timedatectl", "show", "--property=NTPSynchronized", "--value"],
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()
    if synced != "yes":
        return "the system clock is not synchronised"
    try:
        rtc_time = int((rtc / "since_epoch").read_text())
    except (OSError, ValueError):
        return "the RTC cannot be read"
    drift = abs(rtc_time - (clock.time() if now is None else now))
    if drift > MAX_CLOCK_DRIFT:
        return f"the RTC is {drift:.0f} seconds off the system clock"
    return None


def remote_logins(who_output: str | None = None) -> list[str]:
    """Users logged in over the network (SSH). The desktop's automatic login does not count."""
    if who_output is None:
        who_output = subprocess.run(["who"], capture_output=True, text=True, check=False).stdout
    return sorted(
        {line.split()[0] for line in who_output.splitlines() if line.rstrip().endswith(")")}
    )


def day_problem(db: sqlite3.Connection, channel: str, day: date) -> str | None:
    """Why today's work is not finished, or None. Run as the app user."""
    row = db.execute(
        "SELECT status FROM history WHERE channel_id = ? AND publishing_date = ?",
        (channel, day.isoformat()),
    ).fetchone()
    if row is None:
        return "today's word has not been posted"
    if row["status"] not in ("PUBLISHED", "SKIPPED"):
        return f"today's post is {row['status']}"
    return None


def reasons_to_stay_on(
    stay_on_file: Path,
    users: Callable[[], list[str]] = remote_logins,
    clocks: Callable[[], str | None] = clock_problem,
) -> list[str]:
    reasons = []
    if stay_on_file.exists():
        reasons.append(f"{stay_on_file} exists")
    if people := users():
        reasons.append("logged in over SSH: " + ", ".join(people))
    if problem := clocks():
        reasons.append(problem)
    return reasons
