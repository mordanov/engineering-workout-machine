import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Barrier

import pytest

from app.signal_contracts import Signal, SourceStatus
from app.store import SignalStore


FETCHED = "2026-12-15T00:00:00Z"
LATER = "2026-12-15T02:00:00Z"
BETWEEN = "2026-12-15T03:00:00+02:00"


def signal(name, source="harness", fetched_at=FETCHED, topics=None):
    return Signal(
        id=f"{source}-{name}",
        title=name,
        url=f"https://example.org/{name}",
        source=source,
        published_at=None,
        fetched_at=fetched_at,
        excerpt=f"Guide to {name}",
        topics=topics or ["tooling"],
        confidence=0.8,
    )


def test_partial_failure_persists_cached_data_and_last_success_until_recovery(tmp_path, monkeypatch):
    path = tmp_path / "data/signals.db"
    monkeypatch.setenv("SIGNAL_DATABASE_PATH", str(path))
    store = SignalStore.from_environment()
    old = signal("old")
    other = signal("old", source="other")
    store.replace_source("harness", [old], warning_count=2)
    assert SignalStore(path).get_source("harness").warning_count == 2
    store.replace_source("other", [other])
    store.record_source_failure("harness", SourceStatus(
        source="harness", state="stale", fetched_at=None, error="timeout",
    ))
    unavailable = SourceStatus(source="missing", state="unavailable", fetched_at=None, error="offline")
    store.record_source_failure("missing", unavailable)

    reopened = SignalStore(path)
    assert reopened.list_signals() == [old, other]
    assert reopened.list_source_statuses() == [
        SourceStatus(source="harness", state="stale", fetched_at=FETCHED, error="timeout", warning_count=2),
        unavailable,
        SourceStatus(source="other", state="fresh", fetched_at=FETCHED),
    ]

    new = signal("new", fetched_at=LATER)
    reopened.replace_source("harness", [new])
    assert store.list_signals() == [other, new]
    assert store.get_source("harness") == SourceStatus(source="harness", state="fresh", fetched_at=LATER)
    assert store.get_source("unknown") is None


def test_duplicate_url_replaced_and_topic_filter_matches_exact_nested_item(tmp_path):
    store = SignalStore(tmp_path / "signals.db")
    original = signal("context", topics=["contextual"])
    updated = original.model_copy(update={"id": "revised", "topics": ["tooling", "context"]})
    unrelated = signal("another", topics=["contextual"])
    store.replace_source("harness", [original, updated, unrelated])

    assert store.list_signals() == [updated, unrelated]
    assert store.list_signals(topic="context") == [updated]
    assert store.list_signals(topic="contextual") == [unrelated]
    assert store.list_signals(topic="con") == []


def test_interrupted_replacement_rolls_back_rows_and_status(tmp_path):
    path = tmp_path / "signals.db"
    store = SignalStore(path)
    original = signal("old")
    store.replace_source("harness", [original])
    with closing(sqlite3.connect(path)) as db:
        db.execute("""
            CREATE TRIGGER fail_second_insert BEFORE INSERT ON signals
            WHEN EXISTS (SELECT 1 FROM signals)
            BEGIN SELECT RAISE(ABORT, 'write interrupted'); END
        """)

    with pytest.raises(sqlite3.IntegrityError, match="write interrupted"):
        store.replace_source("harness", [signal("one", fetched_at=LATER), signal("two", fetched_at=LATER)])

    assert store.list_signals() == [original]
    assert store.get_source("harness") == SourceStatus(source="harness", state="fresh", fetched_at=FETCHED)


@pytest.mark.parametrize("bad_batch", [
    [],
    [signal("one"), signal("two", source="other")],
    [signal("one", fetched_at="not-a-date")],
    [signal("one").model_copy(update={"published_at": "not-a-date"})],
    [signal("one"), signal("two", fetched_at=LATER)],
    [signal("ä" * 360, fetched_at=LATER)],
])
def test_invalid_replacement_preserves_last_known_good(tmp_path, bad_batch):
    store = SignalStore(tmp_path / "signals.db")
    original = signal("old")
    store.replace_source("harness", [original])
    with pytest.raises(ValueError):
        store.replace_source("harness", bad_batch)
    assert store.list_signals() == [original]


@pytest.mark.parametrize("status", [
    SourceStatus(source="other", state="stale", fetched_at=None, error="timeout"),
    SourceStatus(source="harness", state="fresh", fetched_at=FETCHED, error="timeout"),
    SourceStatus(source="harness", state="stale", fetched_at=FETCHED),
    SourceStatus(source="harness", state="stale", fetched_at=None, error="  "),
    SourceStatus(source="harness", state="stale", fetched_at="invalid", error="timeout"),
    SourceStatus(source="harness", state="unavailable", fetched_at=FETCHED, error="timeout"),
])
def test_invalid_failure_cannot_mark_a_cached_source_unavailable(tmp_path, status):
    store = SignalStore(tmp_path / "signals.db")
    store.replace_source("harness", [signal("old")])
    with pytest.raises(ValueError):
        store.record_source_failure("harness", status)
    assert store.get_source("harness").state == "fresh"


def test_uncached_failure_requires_unavailable_without_fetch_time(tmp_path):
    store = SignalStore(tmp_path / "signals.db")
    with pytest.raises(ValueError):
        store.record_source_failure("harness", SourceStatus(
            source="harness", state="stale", fetched_at=None, error="offline",
        ))
    with pytest.raises(ValueError):
        store.record_source_failure("harness", SourceStatus(
            source="harness", state="unavailable", fetched_at=FETCHED, error="offline",
        ))
    assert store.list_source_statuses() == []


def test_late_results_cannot_replace_a_newer_success(tmp_path):
    store = SignalStore(tmp_path / "signals.db")
    latest = signal("latest", fetched_at=LATER)
    store.replace_source("harness", [latest])
    store.replace_source("harness", [signal("late", fetched_at=BETWEEN)])
    store.record_source_failure("harness", SourceStatus(
        source="harness", state="stale", fetched_at=FETCHED, error="timeout",
    ))
    cold_failure = SourceStatus(source="harness", state="unavailable", fetched_at=None, error="offline")
    store.record_source_failure("harness", cold_failure, observed_at=BETWEEN)
    store.record_source_failure("harness", cold_failure)

    assert store.list_signals() == [latest]
    assert store.get_source("harness") == SourceStatus(source="harness", state="fresh", fetched_at=LATER)


def test_failure_order_survives_reopen_without_losing_last_success(tmp_path):
    path = tmp_path / "signals.db"
    store = SignalStore(path)
    cached = signal("cached")
    store.replace_source("harness", [cached])
    failure = SourceStatus(source="harness", state="stale", fetched_at=FETCHED, error="offline")
    store.record_source_failure("harness", failure, observed_at=LATER)

    reopened = SignalStore(path)
    reopened.record_source_failure("harness", failure.model_copy(update={"error": "timeout"}), observed_at=BETWEEN)
    reopened.replace_source("harness", [signal("late", fetched_at=BETWEEN)])
    assert reopened.get_source("harness") == failure
    assert reopened.list_signals() == [cached]


def test_newer_cold_failure_detects_a_racing_success_and_preserves_it_as_stale(tmp_path):
    store = SignalStore(tmp_path / "signals.db")
    cold_failure = SourceStatus(source="harness", state="unavailable", fetched_at=None, error="offline")
    cached = signal("cached")
    store.replace_source("harness", [cached])
    store.record_source_failure("harness", cold_failure, observed_at=LATER)
    assert store.get_source("harness") == SourceStatus(
        source="harness", state="stale", fetched_at=FETCHED, error="offline",
    )
    assert store.list_signals() == [cached]


@pytest.mark.parametrize("separate_instances", [True, False])
def test_concurrent_cold_failure_and_refresh_keep_newest_result(tmp_path, separate_instances):
    path = tmp_path / "signals.db"
    store = SignalStore(path)
    peer = SignalStore(path) if separate_instances else store
    start = Barrier(2, timeout=5)
    latest = signal("latest", fetched_at=LATER)

    def older_failure():
        start.wait()
        peer.record_source_failure("harness", SourceStatus(
            source="harness", state="unavailable", fetched_at=None, error="offline",
        ), observed_at=BETWEEN)

    with ThreadPoolExecutor(max_workers=1) as pool:
        failure = pool.submit(older_failure)
        start.wait()
        store.replace_source("harness", [latest])
        failure.result(timeout=5)

    assert store.list_signals() == [latest]
    assert store.get_source("harness") == SourceStatus(source="harness", state="fresh", fetched_at=LATER)


def test_invalid_observation_does_not_mutate_cache(tmp_path):
    store = SignalStore(tmp_path / "signals.db")
    failure = SourceStatus(source="harness", state="unavailable", fetched_at=None, error="offline")
    with pytest.raises(ValueError, match="observed_at"):
        store.record_source_failure("harness", failure, observed_at="not-a-timestamp")
    assert store.get_source("harness") is None
