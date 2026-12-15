import os
import sqlite3
from collections import defaultdict
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path
from threading import Lock

from app.signal_contracts import Signal, SourceStatus, parse_timestamp


class SignalStore:
    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._source_locks = defaultdict(Lock)
        with self._connection() as db:
            db.executescript("""
                BEGIN IMMEDIATE;
                CREATE TABLE IF NOT EXISTS signals (
                    source TEXT NOT NULL,
                    url TEXT NOT NULL,
                    data TEXT NOT NULL,
                    PRIMARY KEY (source, url)
                );
                CREATE TABLE IF NOT EXISTS source_status (
                    source TEXT PRIMARY KEY,
                    data TEXT NOT NULL,
                    observed_at TEXT
                );
            """)
            if "observed_at" not in {row[1] for row in db.execute("PRAGMA table_info(source_status)")}:
                db.execute("ALTER TABLE source_status ADD COLUMN observed_at TEXT")

    @classmethod
    def from_environment(cls) -> "SignalStore":
        default = Path(__file__).resolve().parents[1] / "signals.db"
        return cls(os.environ.get("SIGNAL_DATABASE_PATH", default))

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self.path)) as db, db:
            yield db

    @contextmanager
    def _writer(self, source: str) -> Iterator[sqlite3.Connection]:
        with self._source_locks[source], self._connection() as db:
            # Serialize the ordering check and write across store instances, too.
            db.execute("BEGIN IMMEDIATE")
            yield db

    def replace_source(self, source: str, signals: list[Signal], *, warning_count: int = 0) -> None:
        if not signals:
            raise ValueError("Cannot replace a source with an empty result")
        fetched_at = signals[0].fetched_at
        fetched = parse_timestamp(fetched_at)
        rows = []
        for signal in signals:
            if signal.source != source or signal.fetched_at != fetched_at:
                raise ValueError("All signals must belong to the same source and fetch")
            if signal.published_at is not None:
                datetime.fromisoformat(signal.published_at)
            data = signal.model_dump_json()
            Signal.model_validate_json(data)
            rows.append((source, str(signal.url), data))

        status = SourceStatus(source=source, state="fresh", fetched_at=fetched_at, warning_count=warning_count)
        with self._writer(source) as db:
            _, previous = self._read_status(db, source)
            if previous and fetched < parse_timestamp(previous):
                return
            db.execute("DELETE FROM signals WHERE source = ?", (source,))
            db.executemany("INSERT OR REPLACE INTO signals (source, url, data) VALUES (?, ?, ?)", rows)
            self._save_status(db, status, fetched_at)

    def record_source_failure(
        self, source: str, status: SourceStatus, *, observed_at: str | None = None,
    ) -> None:
        """Pass the attempt's timestamp to order failures independently of the cached fetch."""
        if status.source != source or status.state == "fresh" or not (status.error or "").strip():
            raise ValueError("Failure requires a matching source and an error")
        if status.state == "unavailable" and status.fetched_at is not None:
            raise ValueError("Unavailable sources cannot have a successful fetch time")
        if status.fetched_at is not None:
            parse_timestamp(status.fetched_at)
        observed = parse_timestamp(observed_at, "observed_at") if observed_at is not None else None
        with self._writer(source) as db:
            previous, last_update = self._read_status(db, source)
            if observed and last_update and observed <= parse_timestamp(last_update):
                return
            last_fetch = previous.fetched_at if previous else None
            if status.state == "stale" and not last_fetch:
                raise ValueError("A stale source requires a successful fetch")
            if not observed and last_fetch:
                # An untimed failure based on an outdated cache snapshot lost the race.
                if status.state == "unavailable" or status.fetched_at not in (None, last_fetch):
                    return
            failure = SourceStatus(
                source=source, state="stale" if last_fetch else "unavailable",
                fetched_at=last_fetch, error=status.error,
                warning_count=previous.warning_count if previous else 0,
            )
            self._save_status(db, failure, observed_at or last_update)

    @staticmethod
    def _save_status(db: sqlite3.Connection, status: SourceStatus, observed_at: str | None) -> None:
        db.execute(
            "INSERT OR REPLACE INTO source_status (source, data, observed_at) VALUES (?, ?, ?)",
            (status.source, status.model_dump_json(), observed_at),
        )

    @staticmethod
    def _read_status(db: sqlite3.Connection, source: str) -> tuple[SourceStatus | None, str | None]:
        row = db.execute("SELECT data, observed_at FROM source_status WHERE source = ?", (source,)).fetchone()
        if not row:
            return None, None
        status = SourceStatus.model_validate_json(row[0])
        return status, row[1] or status.fetched_at

    def get_source(self, source: str) -> SourceStatus | None:
        with self._connection() as db:
            status, _ = self._read_status(db, source)
            return status

    @staticmethod
    def _read_source_statuses(db: sqlite3.Connection) -> list[SourceStatus]:
        rows = db.execute("SELECT data FROM source_status ORDER BY source")
        return [SourceStatus.model_validate_json(row[0]) for row in rows]

    @staticmethod
    def _read_signals(db: sqlite3.Connection, topic: str | None = None) -> list[Signal]:
        rows = db.execute("""
            SELECT data FROM signals
            WHERE ? IS NULL OR ? IN (SELECT value FROM json_each(data, '$.topics'))
            ORDER BY rowid
        """, (topic, topic))
        return [Signal.model_validate_json(row[0]) for row in rows]

    def snapshot(self) -> tuple[list[Signal], list[SourceStatus]]:
        with self._connection() as db:
            # sqlite3 does not implicitly start a transaction for SELECT statements.
            db.execute("BEGIN")
            return self._read_signals(db), self._read_source_statuses(db)

    def list_source_statuses(self) -> list[SourceStatus]:
        with self._connection() as db:
            return self._read_source_statuses(db)

    def list_signals(self, topic: str | None = None) -> list[Signal]:
        with self._connection() as db:
            return self._read_signals(db, topic)
