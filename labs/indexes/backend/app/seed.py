import hashlib
import os
import random
import sqlite3
import tempfile
from pathlib import Path


STATUSES = ("new", "paid", "shipped", "cancelled")
REGIONS = ("north", "south", "east", "west")


def _iter_rows(rng: random.Random, row_count: int):
    for i in range(1, row_count + 1):
        yield (
            i,
            rng.randint(1, 10_000),
            STATUSES[rng.randrange(len(STATUSES))],
            REGIONS[rng.randrange(len(REGIONS))],
            rng.randint(500, 100_000),
            f"2025-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}",
        )


def create_fixture_database(path: Path, row_count: int = 100_000) -> dict:
    if row_count < 1:
        raise ValueError("row_count must be at least 1")

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    rng = random.Random(20251215)
    temp_path = None
    try:
        file_descriptor, temp_name = tempfile.mkstemp(
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
        )
        temp_path = Path(temp_name)
        os.close(file_descriptor)

        connection = sqlite3.connect(temp_path)
        try:
            with connection:
                connection.execute("BEGIN")
                connection.execute(
                    "CREATE TABLE orders "
                    "(id INTEGER PRIMARY KEY, customer_id INTEGER, status TEXT, region TEXT, "
                    "total_cents INTEGER, created_at TEXT)"
                )
                connection.executemany(
                    "INSERT INTO orders "
                    "(id, customer_id, status, region, total_cents, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    _iter_rows(rng, row_count),
                )
        finally:
            connection.close()

        digest = hashlib.sha256(temp_path.read_bytes()).hexdigest()
        os.replace(temp_path, path)
        temp_path = None
        return {"orders": row_count, "digest": digest}
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
