import multiprocessing
from datetime import date

import pytest

from tamil_word import db, service, wordqueue
from tamil_word.config import Settings
from tamil_word.publishers import PublishFailed
from tamil_word.vocabulary import Word

CHANNEL = "123@newsletter"
DAY = date(2026, 12, 15)
SETTINGS = Settings(channel_id=CHANNEL, retry_count=2)


class FakePublisher:
    def __init__(self, *outcomes, found=()):
        self.outcomes = list(outcomes)  # message IDs or exceptions, in order
        self.found = list(found)  # channel check results (bool or exception), in order
        self.sent: list[str] = []
        self.checked = 0

    def find(self, channel_id: str, text: str) -> bool:
        self.checked += 1
        result = self.found.pop(0)
        if isinstance(result, BaseException):
            raise result
        return result

    def send(self, channel_id: str, text: str) -> str:
        assert channel_id == CHANNEL
        self.sent.append(text)
        outcome = self.outcomes.pop(0) if self.outcomes else "MSG"
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


def word(english, tamil, page_id):
    return Word(english, tuple(tamil), f"https://ta.wiktionary.org/wiki/{english}", page_id, 1)


@pytest.fixture
def database(tmp_path):
    database = db.connect(tmp_path / "v.db")
    words = [word("gift", ["பரிசு"], 1), word("lion", ["சிங்கம்", "அரிமா"], 2)]
    wordqueue.refill(database, words)
    return database


def run(database, publisher, *, day=DAY, dry_run=False, blocked=frozenset(), settings=SETTINGS):
    return service.publish(
        database, settings, publisher, today=day, blocked=set(blocked), dry_run=dry_run
    )


def statuses(database):
    return [tuple(r) for r in database.execute("SELECT publishing_date, status FROM history")]


def test_posts_once_then_skips_the_rest_of_the_day(database):
    publisher = FakePublisher("ID1")
    first = run(database, publisher)
    second = run(database, publisher)
    assert (first.status, second.status) == ("PUBLISHED", "ALREADY_DONE")
    assert len(publisher.sent) == 1
    assert statuses(database) == [("2026-12-15", "PUBLISHED")]


def test_next_day_gets_a_different_word(database):
    publisher = FakePublisher()
    words = {run(database, publisher, day=d).english for d in (DAY, date(2026, 12, 16))}
    assert words == {"gift", "lion"}


def test_dry_run_sends_and_saves_nothing(database):
    publisher = FakePublisher()
    result = run(database, publisher, dry_run=True)
    assert result.status == "PREVIEW" and "தமிழ்" in result.text
    assert publisher.sent == [] and statuses(database) == []


def test_known_failure_retries_the_same_word_until_the_limit(database):
    publisher = FakePublisher(PublishFailed("offline"), PublishFailed("offline"))
    assert run(database, publisher).status == "FAILED"
    assert run(database, publisher).status == "FAILED"
    assert run(database, publisher).status == "GAVE_UP"
    assert len(set(publisher.sent)) == 1  # always the same message


def uncertain(database, day=DAY):
    with pytest.raises(TimeoutError):
        run(database, FakePublisher(TimeoutError("no reply")), day=day)


def test_uncertain_post_found_in_channel_is_not_resent(database):
    uncertain(database)
    assert statuses(database) == [("2026-12-15", "UNKNOWN")]
    publisher = FakePublisher(found=[True])
    assert run(database, publisher).status == "FOUND"
    assert publisher.sent == []
    assert run(database, publisher).status == "ALREADY_DONE"
    assert wordqueue.counts(database)["published"] == 1


def test_uncertain_post_missing_from_channel_is_sent_once_more(database):
    uncertain(database)
    publisher = FakePublisher("ID2", found=[False])
    assert run(database, publisher).status == "PUBLISHED"
    assert len(publisher.sent) == 1 and publisher.checked == 1


def test_nothing_is_sent_when_the_channel_cannot_be_checked(database):
    uncertain(database)
    publisher = FakePublisher(found=[RuntimeError("panic")])
    with pytest.raises(service.NeedsAttention, match="could not be checked"):
        run(database, publisher)
    assert publisher.sent == []
    assert statuses(database) == [("2026-12-15", "UNKNOWN")]


def test_preview_never_touches_whatsapp_for_an_uncertain_post(database):
    uncertain(database)
    publisher = FakePublisher()
    assert run(database, publisher, dry_run=True).status == "UNCERTAIN"
    assert publisher.sent == [] and publisher.checked == 0


def test_missing_posts_count_towards_the_daily_limit(database):
    uncertain(database)  # first send: unknown
    assert run(database, FakePublisher(found=[False]), dry_run=True).status == "UNCERTAIN"
    with pytest.raises(TimeoutError):  # not in channel (try 1 of 2), so sent again: unknown
        run(database, FakePublisher(TimeoutError(), found=[False]))
    publisher = FakePublisher(found=[False])  # not in channel (try 2 of 2): stop
    assert run(database, publisher).status == "GAVE_UP"
    assert publisher.sent == []


def _die_while_sending(path):
    import os

    class Crash:
        def send(self, channel_id, text):
            os._exit(9)  # like a power cut: no Python cleanup at all

    run(db.connect(path), Crash())


def test_process_killed_mid_send_is_checked_in_the_channel(tmp_path, database):
    path = tmp_path / "v.db"
    child = multiprocessing.get_context("spawn").Process(target=_die_while_sending, args=(path,))
    child.start()
    child.join(30)
    assert child.exitcode == 9
    assert statuses(db.connect(path)) == [("2026-12-15", "PROCESSING")]
    publisher = FakePublisher(found=[True])
    assert run(db.connect(path), publisher).status == "FOUND"
    assert publisher.sent == []


def test_resolving_by_hand(database):
    uncertain(database)
    service.resolve(database, CHANNEL, DAY, published=False)
    assert run(database, FakePublisher("ID2")).status == "PUBLISHED"

    uncertain(database, day=date(2026, 12, 16))
    service.resolve(database, CHANNEL, date(2026, 12, 16), published=True)
    assert run(database, FakePublisher(), day=date(2026, 12, 16)).status == "ALREADY_DONE"


def test_published_words_are_never_reused(database):
    publisher = FakePublisher()
    run(database, publisher, day=date(2026, 1, 1))
    run(database, publisher, day=date(2026, 1, 2))
    with pytest.raises(service.NeedsAttention, match="empty"):
        run(database, publisher, day=date(2026, 1, 3))


def test_invalid_and_blocklisted_words_are_rejected_and_skipped(tmp_path):
    database = db.connect(tmp_path / "v.db")
    wordqueue.refill(database, [word("bad", ["abc"], 1)])
    wordqueue.refill(database, [word("Gift", ["பரிசு"], 2), word("lion", ["சிங்கம்"], 3)])
    database.execute("UPDATE vocabulary SET position = id")  # queue order: bad, Gift, lion
    result = run(database, FakePublisher(), blocked={"gift"})
    assert result.english == "lion"
    assert wordqueue.counts(database) == {"published": 1, "rejected": 2}


def test_too_long_message_is_rejected(database):
    settings = Settings(channel_id=CHANNEL, max_message_length=100)
    with pytest.raises(service.NeedsAttention, match="validation"):
        run(database, FakePublisher(), settings=settings)


def test_same_word_in_different_case_is_queued_once(tmp_path):
    database = db.connect(tmp_path / "v.db")
    added = wordqueue.refill(database, [word("Gift", ["பரிசு"], 1), word("gift", ["பரிசு"], 2)])
    assert added == 1


def test_only_one_run_at_a_time(tmp_path):
    lock = tmp_path / "publish.lock"
    with service.single_run(lock), pytest.raises(service.Busy), service.single_run(lock):
        pass


def test_channel_must_be_configured(database):
    with pytest.raises(Exception, match="WHATSAPP_CHANNEL_ID"):
        run(database, FakePublisher(), settings=Settings())


def test_skipped_day_posts_nothing_and_keeps_the_word_for_later(database):
    database.execute("UPDATE vocabulary SET position = id")  # gift, then lion
    service.skip(database, CHANNEL, DAY)
    publisher = FakePublisher()
    assert run(database, publisher).status == "SKIPPED"
    assert publisher.sent == []
    assert run(database, publisher, day=date(2026, 12, 16)).english == "gift"


def test_a_published_day_cannot_be_skipped(database):
    run(database, FakePublisher())
    with pytest.raises(service.NeedsAttention, match="PUBLISHED"):
        service.skip(database, CHANNEL, DAY)


def test_unskip_restores_a_normal_day(database):
    service.skip(database, CHANNEL, DAY)
    service.unskip(database, CHANNEL, DAY)
    assert run(database, FakePublisher()).status == "PUBLISHED"
    with pytest.raises(service.NeedsAttention, match="not marked"):
        service.unskip(database, CHANNEL, DAY)
