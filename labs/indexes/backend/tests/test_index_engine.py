import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest

from app import seed
from app.index_engine import IndexEngine


def test_changing_catalog_options_cannot_change_later_catalogs():
    engine = IndexEngine()
    catalog = engine.catalog()
    original = catalog[0]["options"][0].copy()
    catalog[0]["options"][0].append("other")

    assert engine.catalog()[0]["options"][0] == original


def test_composite_index_uses_equality_and_stops_at_range(tmp_path):
    engine = IndexEngine(tmp_path / "orders.db", row_count=2_000)
    result = engine.run(
        "composite-order",
        columns=["region", "status", "created_at"],
        samples=2,
    )

    plan = " ".join(result.plan)
    assert "USING COVERING INDEX learner_index" in plan
    assert "region=?" in plan and "status=?" in plan and "created_at>?" in plan
    assert "equality" in result.explanation.lower()
    assert "region" in result.explanation and "status" in result.explanation
    assert "range" in result.explanation.lower() and "created_at" in result.explanation
    assert result.rows_returned > 0
    assert len(result.sample_ms) == 2
    assert all(ms >= 0 for ms in result.sample_ms)


@pytest.mark.parametrize(
    "scenario_id, options, message",
    [
        ("unknown", {}, "scenario"),
        ("composite-order", {"columns": ["id"]}, "column"),
        ("composite-order", {"columns": []}, "column"),
        ("composite-order", {"columns": ["status", "status"]}, "column"),
        (
            "composite-order",
            {"columns": ["status", "region", "created_at", "total_cents"]},
            "column",
        ),
        ("composite-order", {"samples": 0}, "samples"),
        ("composite-order", {"samples": 11}, "samples"),
        ("composite-order", {"rewrite_id": "other"}, "rewrite"),
    ],
)
def test_invalid_choices_are_rejected_before_seeding(tmp_path, scenario_id, options, message):
    path = tmp_path / "orders.db"
    engine = IndexEngine(path, row_count=2_000)
    with pytest.raises(ValueError, match=message):
        engine.run(scenario_id, **options)
    assert not path.exists()


def test_full_scan_by_default(tmp_path):
    engine = IndexEngine(tmp_path / "orders.db", row_count=2_000)
    result = engine.run("full-scan-vs-single")

    assert "SCAN orders" in result.plan
    assert "table" in result.explanation.lower() and "scan" in result.explanation.lower()
    assert len(result.sample_ms) == 5
    assert result.rows_returned > 0


def test_cached_fixture_does_not_retain_the_learner_index(tmp_path):
    path = tmp_path / "orders.db"
    engine = IndexEngine(path, row_count=2_000)
    assert not path.exists()
    indexed = engine.run("full-scan-vs-single", ["region"], samples=1)
    assert "SEARCH orders USING INDEX learner_index" in " ".join(indexed.plan)
    seeded = path.stat().st_mtime_ns

    baseline = engine.run("full-scan-vs-single", samples=1)
    assert "SCAN orders" in baseline.plan
    assert baseline.rows_returned == indexed.rows_returned
    assert path.stat().st_mtime_ns == seeded
    assert list(tmp_path.iterdir()) == [path]


def test_concurrent_first_runs_seed_once_and_use_isolated_indexes(tmp_path, monkeypatch):
    path = tmp_path / "orders.db"
    engine = IndexEngine(path, row_count=2_000)
    seeded = []
    create_fixture = seed.create_fixture_database

    def record_seed(destination, row_count):
        seeded.append(destination)
        return create_fixture(destination, row_count=row_count)

    monkeypatch.setattr(seed, "create_fixture_database", record_seed)
    choices = [None, ["region"], None, ["region"]]
    start = Barrier(len(choices), timeout=5)

    def run(columns):
        start.wait()
        return engine.run("full-scan-vs-single", columns, samples=1)

    with ThreadPoolExecutor(max_workers=len(choices)) as pool:
        results = list(pool.map(run, choices))

    assert seeded == [path]
    assert len({result.rows_returned for result in results}) == 1
    for columns, result in zip(choices, results):
        expected = "SEARCH orders USING INDEX learner_index" if columns else "SCAN orders"
        assert expected in " ".join(result.plan)


def test_failed_index_creation_removes_the_temporary_database(tmp_path, monkeypatch):
    path = tmp_path / "orders.db"
    seed.create_fixture_database(path, row_count=100)
    engine = IndexEngine(path)
    connect = sqlite3.connect
    copies = []

    def open_read_only(database):
        copies.append(Path(database))
        connection = connect(database)
        connection.execute("PRAGMA query_only = ON")
        return connection

    monkeypatch.setattr(sqlite3, "connect", open_read_only)
    with pytest.raises(sqlite3.OperationalError, match="readonly"):
        engine.run("full-scan-vs-single", ["region"], samples=1)

    assert not copies[0].parent.exists()
    assert list(tmp_path.iterdir()) == [path]


def test_range_stops_before_the_later_equality_column(tmp_path):
    engine = IndexEngine(tmp_path / "orders.db", row_count=2_000)
    result = engine.run("range-stop", ["region", "created_at", "status"], samples=1)

    plan = " ".join(result.plan)
    assert "region=?" in plan and "created_at>?" in plan
    assert "status=?" not in plan
    assert "stops" in result.explanation and "status" in result.explanation


def test_adding_the_projected_column_avoids_table_lookups(tmp_path):
    engine = IndexEngine(tmp_path / "orders.db", row_count=2_000)
    narrow = engine.run("covering-index", ["region", "status"], samples=1)
    covering = engine.run("covering-index", ["region", "status", "total_cents"], samples=1)

    assert "USING INDEX learner_index" in " ".join(narrow.plan)
    assert "USING COVERING INDEX learner_index" in " ".join(covering.plan)
    assert covering.rows_returned == narrow.rows_returned > 0
    assert "table lookup" in narrow.explanation
    assert "covers" in covering.explanation


def test_preset_rewrite_restores_index_search_without_changing_matching_rows(tmp_path):
    engine = IndexEngine(tmp_path / "orders.db", row_count=2_000)
    original = engine.run("like-function", ["region"], samples=1)
    rewritten = engine.run("like-function", ["region"], samples=1, rewrite_id="direct")

    assert "SCAN orders" in " ".join(original.plan)
    assert "SEARCH orders" in " ".join(rewritten.plan)
    assert original.rows_returned == rewritten.rows_returned > 0


def test_read_write_tradeoff_explains_index_maintenance(tmp_path):
    engine = IndexEngine(tmp_path / "orders.db", row_count=2_000)
    result = engine.run("read-write-cost", ["customer_id"], samples=1)

    assert "customer_id=?" in " ".join(result.plan)
    assert result.rows_returned > 0
    assert "write" in result.explanation and "storage" in result.explanation
