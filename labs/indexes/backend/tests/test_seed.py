import hashlib
import sqlite3

import pytest

import app.seed as seed_module
from app.seed import create_fixture_database


def test_fixture_is_deterministic_and_large_enough(tmp_path):
    first_path = tmp_path / "orders.db"
    second_path = tmp_path / "other.db"

    first = create_fixture_database(first_path, row_count=2_000)
    second = create_fixture_database(second_path, row_count=2_000)

    assert first == second
    assert first["orders"] == 2_000
    assert len(first["digest"]) == 64
    assert first["digest"] == hashlib.sha256(first_path.read_bytes()).hexdigest()
    assert second["digest"] == hashlib.sha256(second_path.read_bytes()).hexdigest()

    for database_path in (first_path, second_path):
        with sqlite3.connect(database_path) as connection:
            count = connection.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
        assert count == 2_000


@pytest.mark.parametrize("row_count", [0, -1])
def test_invalid_row_count_preserves_existing_destination(tmp_path, row_count):
    destination = tmp_path / "orders.db"
    previous = b"existing fixture"
    destination.write_bytes(previous)

    with pytest.raises(ValueError, match="row_count"):
        create_fixture_database(destination, row_count=row_count)

    assert destination.read_bytes() == previous


def test_generation_failure_preserves_existing_destination(tmp_path, monkeypatch):
    destination = tmp_path / "orders.db"
    previous = b"existing fixture"
    destination.write_bytes(previous)

    def fail_row_generation(*args):
        raise RuntimeError("row generation failed")
        yield

    monkeypatch.setattr(seed_module, "_iter_rows", fail_row_generation, raising=False)

    with pytest.raises(RuntimeError, match="row generation failed"):
        create_fixture_database(destination, row_count=25)

    assert destination.read_bytes() == previous
    assert list(tmp_path.glob(f".{destination.name}.*.tmp")) == []
