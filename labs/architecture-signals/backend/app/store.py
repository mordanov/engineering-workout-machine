import os
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path

from app.signal_contracts import ArchitectureSignal, SourceStatus


def _instant(value: str) -> datetime:
    if not isinstance(value, str) or value[10:11] not in ("T", "t", " "):
        raise ValueError("Expected an ISO timestamp")
    timestamp = datetime.fromisoformat(value)
    return timestamp if timestamp.tzinfo else timestamp.replace(tzinfo=UTC)


class SignalStore:
    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS signals (
                    source TEXT NOT NULL,
                    signal_id TEXT NOT NULL,
                    position INTEGER NOT NULL,
                    data TEXT NOT NULL,
                    PRIMARY KEY (source, signal_id)
                );
                CREATE TABLE IF NOT EXISTS source_status (
                    source TEXT PRIMARY KEY,
                    data TEXT NOT NULL,
                    observed_at TEXT NOT NULL
                );
            """)

    @classmethod
    def from_env(cls) -> "SignalStore":
        default = Path(__file__).resolve().parents[1] / "signals.db"
        return cls(os.environ.get("SIGNAL_DATABASE_PATH", default))

    from_environment = from_env

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self.path)) as db, db:
            yield db

    @contextmanager
    def _writer(self) -> Iterator[sqlite3.Connection]:
        with self._connection() as db:
            # Lock before checking the last observation, including across store instances.
            db.execute("BEGIN IMMEDIATE")
            yield db

    @staticmethod
    def _status(db: sqlite3.Connection, source: str) -> tuple[SourceStatus, str | None]:
        row = db.execute(
            "SELECT data, observed_at FROM source_status WHERE source = ?", (source,),
        ).fetchone()
        if not row:
            return SourceStatus(state="unavailable", fetched_at=None), None
        return SourceStatus.model_validate_json(row[0]), row[1]

    @staticmethod
    def _save_status(
        db: sqlite3.Connection, source: str, status: SourceStatus, observed_at: str,
    ) -> None:
        db.execute(
            "INSERT OR REPLACE INTO source_status (source, data, observed_at) VALUES (?, ?, ?)",
            (source, status.model_dump_json(), observed_at),
        )

    def replace_signals(
        self, signals: list[ArchitectureSignal], *, source: str = "dear-architects",
        warning_count: int = 0, observed_at: str | None = None,
    ) -> None:
        if not signals:
            raise ValueError("Cannot replace a source with an empty result")
        fetched_at = signals[0].fetched_at
        observed = _instant(fetched_at)
        if observed_at is not None:
            observed = _instant(observed_at)
        status = SourceStatus(state="fresh", fetched_at=fetched_at, warning_count=warning_count)
        rows = []
        for position, signal in enumerate(signals):
            data = signal.model_dump_json()
            record = ArchitectureSignal.model_validate_json(data)
            if record.source.casefold().replace(" ", "-") != source or record.fetched_at != fetched_at:
                raise ValueError("All signals must belong to the same source and fetch")
            if record.url.scheme != "https":
                raise ValueError("Resource links must use HTTPS")
            if record.published_at is not None:
                datetime.fromisoformat(record.published_at)
            rows.append((source, record.id, position, data))
        with self._writer() as db:
            _, last_update = self._status(db, source)
            if last_update and observed < _instant(last_update):
                return
            db.execute("DELETE FROM signals WHERE source = ?", (source,))
            db.executemany("""
                INSERT OR REPLACE INTO signals (source, signal_id, position, data)
                VALUES (?, ?, ?, ?)
            """, rows)
            self._save_status(db, source, status, observed_at or fetched_at)

    def record_source_failure(self, source: str, error: str, *, observed_at: str) -> None:
        observed = _instant(observed_at)
        with self._writer() as db:
            previous, last_update = self._status(db, source)
            if last_update and observed <= _instant(last_update):
                return
            status = SourceStatus(
                state="stale" if previous.fetched_at else "unavailable",
                fetched_at=previous.fetched_at,
                error=error,
                warning_count=previous.warning_count,
            )
            self._save_status(db, source, status, observed_at)

    mark_stale = record_source_failure

    def get_status(self, source: str) -> SourceStatus:
        with self._connection() as db:
            return self._status(db, source)[0]

    def list_signals(self, topic: str | None = None) -> list[ArchitectureSignal]:
        with self._connection() as db:
            rows = db.execute("""
                SELECT data FROM signals
                WHERE ? IS NULL OR ? IN (SELECT value FROM json_each(data, '$.topics'))
                ORDER BY source, position
            """, (topic, topic))
            return [ArchitectureSignal.model_validate_json(row[0]) for row in rows]

    def list_signal_ids(self) -> list[str]:
        return [signal.id for signal in self.list_signals()]
