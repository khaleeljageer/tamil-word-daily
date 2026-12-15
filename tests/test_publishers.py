"""The parent side of the worker protocol, using small fake worker scripts."""

import sys

import pytest

from tamil_word.publishers import PublishFailed, PublishUncertain, WhatsAppPublisher
from tamil_word.worker import MARK


def publisher(tmp_path, body: str, timeout: float = 5) -> WhatsAppPublisher:
    script = tmp_path / "fake_worker.py"
    script.write_text(
        "import json, os, sys, time\n"
        "job = json.load(sys.stdin)\n"
        f"def report(**e): print({MARK!r} + json.dumps(e), flush=True)\n"
        "print('library noise on stdout', flush=True)\n" + body
    )
    return WhatsAppPublisher(tmp_path / "s.db", timeout=timeout, command=[sys.executable, script])


def test_success_returns_the_message_id(tmp_path):
    fake = publisher(tmp_path, "report(event='attempting'); report(event='sent', id='ABC')")
    assert fake.send("1@newsletter", "text") == "ABC"


def test_error_before_sending_is_a_safe_failure(tmp_path):
    fake = publisher(tmp_path, "report(event='error', error='not logged in'); sys.exit(1)")
    with pytest.raises(PublishFailed, match="not logged in"):
        fake.send("1@newsletter", "text")


def test_crash_after_starting_to_send_is_uncertain(tmp_path):
    fake = publisher(tmp_path, "report(event='attempting'); os._exit(2)")  # like a Go panic
    with pytest.raises(PublishUncertain):
        fake.send("1@newsletter", "text")


def test_crash_before_sending_is_a_safe_failure(tmp_path):
    fake = publisher(tmp_path, "sys.stderr.write('panic: boom\\n'); os._exit(2)")
    with pytest.raises(PublishFailed, match="panic: boom"):
        fake.send("1@newsletter", "text")


def test_hung_worker_after_starting_to_send_is_killed_and_uncertain(tmp_path):
    fake = publisher(tmp_path, "report(event='attempting'); time.sleep(60)", timeout=-29)
    with pytest.raises(PublishUncertain, match="killed"):
        fake.send("1@newsletter", "text")


def test_check_reports_found_and_raises_when_it_cannot_tell(tmp_path):
    found = publisher(tmp_path, "report(event='checked', found=job['text'] == 'hello')")
    assert found.find("1@newsletter", "hello") is True
    assert found.find("1@newsletter", "other") is False
    broken = publisher(tmp_path, "os._exit(3)")
    with pytest.raises(RuntimeError):
        broken.find("1@newsletter", "hello")


def test_job_reaches_the_worker(tmp_path):
    fake = publisher(
        tmp_path,
        "assert job['action'] == 'send' and job['text'] == 'தமிழ்'\n"
        "report(event='attempting'); report(event='sent', id=job['channel_id'])",
    )
    assert fake.send("1@newsletter", "தமிழ்") == "1@newsletter"


def test_not_found_is_only_trusted_when_every_post_could_be_read():
    from tamil_word.whatsapp import WhatsAppError
    from tamil_word.worker import is_posted

    assert is_posted(["older", " today "], "today") is True
    assert is_posted(["", "today"], "today") is True
    assert is_posted(["older", "other"], "today") is False
    assert is_posted([], "today") is False
    with pytest.raises(WhatsAppError, match="no text"):
        is_posted(["older", ""], "today")
