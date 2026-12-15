import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Barrier

import pytest
from pydantic import HttpUrl

from app.archive_adapter import parse_issue
from app.signal_contracts import SourceStatus
from app.store import SignalStore


SOURCE = "dear-architects"
PREVIEW = "https://deararchitects.xyz/p/315"
FETCHED = "2026-12-15T01:00:00Z"
FAILED = "2026-12-15T02:00:00Z"
RECOVERED = "2026-12-15T03:00:00Z"


def signal(name, fetched_at=FETCHED):
    html = f'<a href="https://example.org/{name}"><h2>{name}</h2></a>'
    return parse_issue(html, "Issue 315", PREVIEW, max_links=1, fetched_at=fetched_at)[0]


def test_failed_refresh_preserves_last_issue_until_recovery(tmp_path, monkeypatch):
    path = tmp_path / "architecture/signals.db"
    monkeypatch.setenv("SIGNAL_DATABASE_PATH", str(path))
    store = SignalStore.from_env()
    old = signal("old")
    store.replace_signals([old], warning_count=2)
    store.record_source_failure(SOURCE, "timeout", observed_at=FAILED)

    reopened = SignalStore(path)
    assert reopened.list_signals() == [old]
    assert reopened.get_status(SOURCE).model_dump() == {
        "state": "stale", "fetched_at": FETCHED, "error": "timeout", "warning_count": 2,
    }

    new = signal("new", RECOVERED)
    reopened.replace_signals([new])
    assert store.list_signal_ids() == [new.id]
    assert store.get_status(SOURCE) == SourceStatus(state="fresh", fetched_at=RECOVERED)


def test_duplicate_urls_and_exact_topic_filter(tmp_path):
    store = SignalStore(tmp_path / "signals.db")
    old = signal("one")
    updated = old.model_copy(update={"title": "New title", "topics": ["Data", "Systems"]})
    other = signal("two").model_copy(update={"topics": ["Data platforms"]})
    store.replace_signals([old, updated, other])
    assert store.list_signals() == [updated, other]
    assert store.list_signals(topic="Data") == [updated]
    assert store.list_signals(topic="Systems") == [updated]
    assert store.list_signals(topic="platforms") == []


def test_snapshot_pairs_source_status_with_its_cached_signals(tmp_path):
    store = SignalStore(tmp_path / "signals.db")
    cached = signal("old")
    store.replace_signals([cached])
    other = signal("other", RECOVERED).model_copy(update={"source": "Other"})
    store.replace_signals([other], source="other")
    store.record_source_failure(SOURCE, "issue failure", observed_at=FAILED, warning_count=3)

    snapshot = store.snapshot(SOURCE)
    assert snapshot.status == SourceStatus(
        state="stale", fetched_at=FETCHED, error="issue failure", warning_count=3,
    )
    assert snapshot.signals == [cached]
    assert store.snapshot("other").signals == [other]


def test_repeated_resource_keeps_each_issue_and_position_after_reopen(tmp_path):
    path = tmp_path / "signals.db"
    a = '<a href="https://example.org/a"><h2>A</h2></a>'
    b = '<a href="https://example.org/b"><h2>B</h2></a>'
    current = parse_issue(a + b, "Updates", PREVIEW, max_links=10, fetched_at=FETCHED)
    previous = parse_issue(a, "Updates", "https://deararchitects.xyz/p/314", max_links=10, fetched_at=FETCHED)
    assert current[0].id != previous[0].id

    SignalStore(path).replace_signals(current + previous)
    stored = SignalStore(path).list_signals()
    assert [(item.issue_url.path, item.title) for item in stored] == [
        ("/p/315", "A"), ("/p/315", "B"), ("/p/314", "A")
    ]
    assert stored == current + previous


@pytest.mark.parametrize("batch", [
    [],
    [signal("one", "not-a-time")],
    [signal("one"), signal("two", RECOVERED)],
    [signal("other").model_copy(update={"source": "Other"})],
    [signal("bad").model_copy(update={"published_at": "invalid"})],
    [signal("bad").model_copy(update={"url": HttpUrl("http://example.org/")})],
    [signal("bad").model_copy(update={"issue_url": HttpUrl("http://deararchitects.xyz/p/315")})],
    [signal("bad").model_copy(update={"url": HttpUrl("https://example.org/" + "é" * 500)})],
])
def test_invalid_batch_does_not_discard_cached_signals(tmp_path, batch):
    store = SignalStore(tmp_path / "signals.db")
    old = signal("old")
    store.replace_signals([old])
    with pytest.raises(ValueError):
        store.replace_signals(batch)
    assert store.list_signals() == [old]
    assert store.get_status(SOURCE) == SourceStatus(state="fresh", fetched_at=FETCHED)


def test_interrupted_status_write_rolls_back_signal_replacement(tmp_path):
    path = tmp_path / "signals.db"
    store = SignalStore(path)
    old = signal("old")
    store.replace_signals([old])
    with closing(sqlite3.connect(path)) as db:
        db.execute("""
            CREATE TRIGGER fail_status BEFORE INSERT ON source_status
            BEGIN SELECT RAISE(ABORT, 'interrupted'); END
        """)

    with pytest.raises(sqlite3.IntegrityError, match="interrupted"):
        store.replace_signals([signal("new", RECOVERED)])
    assert store.list_signals() == [old]
    assert store.get_status(SOURCE) == SourceStatus(state="fresh", fetched_at=FETCHED)


def test_late_attempts_cannot_override_a_newer_failure_after_reopen(tmp_path):
    path = tmp_path / "signals.db"
    store = SignalStore(path)
    old = signal("old")
    store.replace_signals([old])
    store.record_source_failure(SOURCE, "timeout", observed_at=FAILED)

    reopened = SignalStore(path)
    reopened.replace_signals([signal("late", "2026-12-15T04:30:00+03:00")])
    reopened.record_source_failure(SOURCE, "old error", observed_at=FETCHED)
    assert store.list_signals() == [old]
    assert store.get_status(SOURCE) == SourceStatus(state="stale", fetched_at=FETCHED, error="timeout")


def test_omitted_or_older_failure_cannot_mark_a_newer_success_stale(tmp_path):
    store = SignalStore(tmp_path / "signals.db")
    latest = signal("latest", RECOVERED)
    store.replace_signals([latest])
    with pytest.raises(TypeError):
        store.record_source_failure(SOURCE, "missing time")
    with pytest.raises(ValueError):
        store.record_source_failure(SOURCE, "invalid time", observed_at=None)
    store.record_source_failure(SOURCE, "older failure", observed_at=FAILED)
    assert store.get_status(SOURCE) == SourceStatus(state="fresh", fetched_at=RECOVERED)
    assert store.list_signals() == [latest]


def test_cold_failure_is_unavailable_until_a_newer_observation(tmp_path):
    store = SignalStore(tmp_path / "signals.db")
    store.record_source_failure(SOURCE, "offline", observed_at=FAILED)
    store.replace_signals([signal("old")])
    assert store.get_status(SOURCE) == SourceStatus(state="unavailable", fetched_at=None, error="offline")
    assert store.list_signals() == []
    store.replace_signals([signal("new", RECOVERED)])
    store.record_source_failure(SOURCE, "timeout", observed_at=RECOVERED)
    assert store.get_status(SOURCE).state == "fresh"


def test_attempt_order_is_independent_of_fetch_completion_time(tmp_path):
    store = SignalStore(tmp_path / "signals.db")
    store.replace_signals([signal("old")])
    store.record_source_failure(SOURCE, "timeout", observed_at=FAILED)
    late = signal("late", RECOVERED)
    store.replace_signals([late], observed_at="2026-12-15T01:30:00Z")
    assert store.list_signal_ids() == [signal("old").id]
    assert store.get_status(SOURCE).state == "stale"
    store.replace_signals([late], observed_at="2026-12-15T02:30:00Z")
    assert store.get_status(SOURCE) == SourceStatus(state="fresh", fetched_at=RECOVERED)


@pytest.mark.parametrize("observed", ["", "bad date", "2026-12-15"])
def test_invalid_observation_does_not_change_cache(tmp_path, observed):
    store = SignalStore(tmp_path / "signals.db")
    store.replace_signals([signal("good")])
    with pytest.raises(ValueError):
        store.record_source_failure(SOURCE, "error", observed_at=observed)
    with pytest.raises(ValueError):
        store.replace_signals([signal("late", RECOVERED)], observed_at=observed)
    assert store.get_status(SOURCE).state == "fresh"


@pytest.mark.parametrize("separate_store", [False, True])
def test_racing_refreshes_keep_newest_success(tmp_path, separate_store):
    path = tmp_path / "signals.db"
    store = SignalStore(path)
    other = SignalStore(path) if separate_store else store
    barrier = Barrier(3, timeout=5)
    latest = signal("latest", RECOVERED)

    def attempt(action, *args, **kwargs):
        barrier.wait()
        action(*args, **kwargs)

    with ThreadPoolExecutor(max_workers=3) as executor:
        futures = [
            executor.submit(attempt, store.replace_signals, [latest]),
            executor.submit(attempt, other.replace_signals, [signal("old")]),
            executor.submit(attempt, other.record_source_failure, SOURCE, "timeout", observed_at=FAILED),
        ]
        for future in futures:
            future.result()
    assert store.list_signals() == [latest]
    assert store.get_status(SOURCE) == SourceStatus(state="fresh", fetched_at=RECOVERED)
