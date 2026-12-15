"""Ways of delivering a post. The service needs send() and find()."""

import json
import subprocess
import sys
from pathlib import Path
from typing import Protocol

from tamil_word.worker import MARK


class PublishFailed(Exception):
    """The post certainly did not go out, so it is safe to try again."""


class PublishUncertain(Exception):
    """The post may or may not have gone out."""


class Publisher(Protocol):
    def send(self, channel_id: str, text: str) -> str:
        """Post the text and return its message ID.

        Raise PublishFailed if it certainly was not posted. Any other exception means unknown.
        """

    def find(self, channel_id: str, text: str) -> bool:
        """Whether the text is among the channel's recent posts. Raise if it cannot tell."""


class WhatsAppPublisher:
    """Runs each WhatsApp job in a child process (tamil_word.worker)."""

    def __init__(self, session: Path, timeout: float = 60, command: list[str] | None = None):
        self.session = session
        self.timeout = timeout
        self.command = command or [sys.executable, "-m", "tamil_word.worker"]

    def _run(self, job: dict) -> tuple[list[dict], int | None, str]:
        job = job | {"session": str(self.session), "timeout": self.timeout}
        try:
            done = subprocess.run(
                self.command,
                check=False,
                input=json.dumps(job),
                capture_output=True,
                text=True,
                timeout=self.timeout + 30,  # the worker gives up first; this is the backstop
            )
            output, code, errors = done.stdout, done.returncode, done.stderr
        except subprocess.TimeoutExpired as exc:
            output, code, errors = _text(exc.stdout), None, "worker timed out and was killed"
        events = [
            json.loads(line[len(MARK) :]) for line in output.splitlines() if line.startswith(MARK)
        ]
        return events, code, errors

    def send(self, channel_id: str, text: str) -> str:
        events, code, errors = self._run({"action": "send", "channel_id": channel_id, "text": text})
        kinds = {e["event"]: e for e in events}
        if "sent" in kinds:
            return kinds["sent"]["id"]
        reason = kinds.get("error", {}).get("error") or _last_line(errors) or f"exit code {code}"
        if "attempting" in kinds:
            raise PublishUncertain(reason)
        raise PublishFailed(reason)

    def notify(self, text: str) -> str:
        """Send a message to the account's own chat ("Message yourself")."""
        events, code, errors = self._run({"action": "notify", "text": text})
        for event in events:
            if event["event"] == "sent":
                return event["id"]
        reason = next((e["error"] for e in events if e["event"] == "error"), None)
        raise RuntimeError(reason or _last_line(errors) or f"exit code {code}")

    def find(self, channel_id: str, text: str) -> bool:
        events, code, errors = self._run({"action": "find", "channel_id": channel_id, "text": text})
        for event in events:
            if event["event"] == "checked":
                return event["found"]
        reason = next((e["error"] for e in events if e["event"] == "error"), None)
        raise RuntimeError(reason or _last_line(errors) or f"exit code {code}")


def _text(value: bytes | str | None) -> str:
    return value.decode(errors="replace") if isinstance(value, bytes) else value or ""


def _last_line(text: str) -> str:
    lines = [line for line in text.strip().splitlines() if line.strip()]
    return lines[-1][:300] if lines else ""
