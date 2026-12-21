"""Settings from environment variables, with an optional .env file for defaults."""

import os
from dataclasses import dataclass, field
from datetime import time
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


class ConfigError(Exception):
    pass


def _read_env_file(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    values = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.split(" #")[0].strip().strip("\"'")
    return values


def _flag(value: str, name: str) -> bool:
    if value.lower() in ("1", "true", "yes", "on"):
        return True
    if value.lower() in ("0", "false", "no", "off"):
        return False
    raise ConfigError(f"{name} must be true or false, not {value!r}")


@dataclass(frozen=True)
class Settings:
    database: Path = Path("data/vocabulary.db")
    session: Path = Path("data/session/whatsapp.db")
    channel_id: str = ""
    timezone: ZoneInfo = field(default_factory=lambda: ZoneInfo("Asia/Kolkata"))
    heading: str = "தினம் ஒரு தமிழ்ச்சொல்"
    hashtag: str = "தினம்ஒருதமிழ்ச்சொல்"
    include_source: bool = True
    max_equivalents: int = 3
    max_message_length: int = 1000
    max_attempts: int = 30
    retry_count: int = 3
    dry_run: bool = True
    wikimedia_contact: str | None = None
    backups: Path = Path("data/backups")
    alert_whatsapp: bool = True
    power_saving: bool = False
    wake_time: time = time(7, 45)
    stay_on_file: Path = Path("data/stay-on")

    @classmethod
    def load(cls, env: dict[str, str] | None = None, env_file: Path = Path(".env")) -> "Settings":
        values = _read_env_file(env_file) | dict(os.environ if env is None else env)

        def get(name: str, default: str = "") -> str:
            return values.get(name, default).strip()

        def number(name: str, default: int, low: int = 1) -> int:
            raw = get(name, str(default))
            if not raw.isdigit() or int(raw) < low:
                raise ConfigError(f"{name} must be a whole number of at least {low}, not {raw!r}")
            return int(raw)

        try:
            timezone = ZoneInfo(get("TZ", "Asia/Kolkata"))
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ConfigError(f"Unknown time zone {get('TZ')!r}") from exc
        try:
            wake_time = time.fromisoformat(get("WAKE_TIME", "07:45"))
        except ValueError as exc:
            raise ConfigError(f"WAKE_TIME must be HH:MM, not {get('WAKE_TIME')!r}") from exc
        channel = get("WHATSAPP_CHANNEL_ID")
        if channel and not channel.endswith("@newsletter"):
            raise ConfigError("WHATSAPP_CHANNEL_ID must end in @newsletter")
        return cls(
            database=Path(get("DATABASE_PATH", "data/vocabulary.db")),
            session=Path(get("WHATSAPP_SESSION_PATH", "data/session/whatsapp.db")),
            channel_id=channel,
            timezone=timezone,
            heading=get("MESSAGE_HEADING", cls.heading),
            hashtag=get("MESSAGE_HASHTAG", cls.hashtag).lstrip("#"),
            include_source=_flag(get("INCLUDE_SOURCE", "true"), "INCLUDE_SOURCE"),
            max_equivalents=number("MAX_TAMIL_EQUIVALENTS", 3),
            max_message_length=number("MAX_MESSAGE_LENGTH", 1000, low=100),
            max_attempts=number("MAX_FETCH_ATTEMPTS", 30),
            retry_count=number("RETRY_COUNT", 3),
            dry_run=_flag(get("DRY_RUN", "true"), "DRY_RUN"),
            wikimedia_contact=get("WIKIMEDIA_CONTACT") or None,
            backups=Path(get("BACKUP_PATH", "data/backups")),
            alert_whatsapp=_flag(get("ALERT_WHATSAPP", "true"), "ALERT_WHATSAPP"),
            power_saving=_flag(get("POWER_SAVING", "false"), "POWER_SAVING"),
            wake_time=wake_time,
            stay_on_file=Path(get("STAY_ON_FILE", "data/stay-on")),
        )

    def require_channel(self) -> str:
        if not self.channel_id:
            raise ConfigError("Set WHATSAPP_CHANNEL_ID (see: uv run tamil-word channels)")
        return self.channel_id
