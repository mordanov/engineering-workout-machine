import sqlite3
from contextlib import closing
from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from threading import Lock
from time import perf_counter

from app import seed
from app.index_contracts import IndexObservation


@dataclass(frozen=True)
class _Scenario:
    title: str
    sql: str
    objective: str
    prediction: str
    options: list[list[str]]
    counterexample: str
    rewrites: dict[str, str] = field(default_factory=dict)


_COLUMNS = {"region", "status", "customer_id", "created_at", "total_cents"}
_BY_REGION = "SELECT id, total_cents FROM orders WHERE region = 'north'"
_SCENARIOS = {
    "full-scan-vs-single": _Scenario(
        title="Full scan versus a single-column index",
        sql=_BY_REGION,
        objective="Compare a table scan with finding orders by region.",
        prediction="How will an index on region change the plan?",
        options=[["region"], ["customer_id"]],
        counterexample="Try indexing customer_id instead. Can it locate northern orders?",
    ),
    "composite-order": _Scenario(
        title="Composite column order",
        sql=(
            "SELECT id FROM orders WHERE region = 'north' AND status = 'paid' "
            "AND created_at >= '2025-07-01'"
        ),
        objective="Use two equality conditions before a date range.",
        prediction="Which column order will let SQLite search on all three conditions?",
        options=[["region", "status", "created_at"], ["created_at", "region", "status"]],
        counterexample="Put created_at first. Which conditions leave the search prefix?",
    ),
    "range-stop": _Scenario(
        title="Where a range stops the search",
        sql=(
            "SELECT id, status FROM orders WHERE region = 'south' "
            "AND created_at >= '2025-04-01' AND status = 'shipped'"
        ),
        objective="Distinguish search conditions from filters after a date range.",
        prediction="Can status narrow the search after a range on created_at?",
        options=[["region", "created_at", "status"], ["region", "status", "created_at"]],
        counterexample="Move status before created_at and compare the search conditions.",
    ),
    "covering-index": _Scenario(
        title="Covering index",
        sql="SELECT total_cents FROM orders WHERE region = 'north' AND status = 'paid'",
        objective="Read order totals directly from the index.",
        prediction="Which columns let SQLite skip table lookups?",
        options=[["region", "status"], ["region", "status", "total_cents"]],
        counterexample="Remove total_cents. Can the index still supply the selected value?",
    ),
    "like-function": _Scenario(
        title="Function on an indexed column",
        sql="SELECT id, total_cents FROM orders WHERE lower(region) = 'north'",
        objective="Compare lower(region) with a direct comparison on lowercase data.",
        prediction="Can SQLite search a plain region index through lower()?",
        options=[["region"]],
        counterexample="Try the direct comparison with the same index.",
        rewrites={"direct": _BY_REGION},
    ),
    "read-write-cost": _Scenario(
        title="Read benefit and write cost",
        sql="SELECT status, total_cents FROM orders WHERE customer_id = 7589",
        objective="Weigh a customer lookup against index storage and maintenance.",
        prediction="Does a wider index save a table lookup for this read?",
        options=[["customer_id"], ["customer_id", "status", "total_cents"]],
        counterexample="Would you keep the wider index if most operations were inserts?",
    ),
}


class UnknownScenario(ValueError):
    pass


class InvalidChoice(ValueError):
    pass


class IndexEngine:
    def __init__(self, path: Path | None = None, row_count: int = 100_000):
        self._path = path
        self._row_count = row_count
        self._cache: TemporaryDirectory | None = None
        self._seed_lock = Lock()

    def catalog(self) -> list[dict[str, object]]:
        return [
            {
                "id": scenario_id,
                "title": scenario.title,
                "objective": scenario.objective,
                "prediction": scenario.prediction,
                "options": deepcopy(scenario.options),
                "counterexample": scenario.counterexample,
                "rewrites": list(scenario.rewrites),
            }
            for scenario_id, scenario in _SCENARIOS.items()
        ]

    def _fixture(self) -> Path:
        with self._seed_lock:
            if self._path is None:
                self._cache = TemporaryDirectory(dir=".")
                self._path = Path(self._cache.name) / "orders.db"
            if not self._path.exists():
                seed.create_fixture_database(self._path, row_count=self._row_count)
            return self._path

    def run(
        self,
        scenario_id: str,
        columns: list[str] | None = None,
        samples: int = 5,
        rewrite_id: str | None = None,
    ) -> IndexObservation:
        scenario = _SCENARIOS.get(scenario_id)
        if scenario is None:
            raise UnknownScenario(f"Unknown scenario: {scenario_id}")
        if columns is not None:
            columns = list(columns)
            selected = set(columns)
            if (
                not 1 <= len(columns) <= 3
                or len(selected) != len(columns)
                or not selected <= _COLUMNS
            ):
                raise InvalidChoice("Choose one to three distinct allowed index columns")
        if type(samples) is not int or not 1 <= samples <= 10:
            raise InvalidChoice("Choose between 1 and 10 samples")
        sql = scenario.sql
        if rewrite_id is not None:
            if rewrite_id not in scenario.rewrites:
                raise InvalidChoice("Unknown rewrite for this scenario")
            sql = scenario.rewrites[rewrite_id]

        base = self._fixture()
        with TemporaryDirectory(dir=base.parent) as directory:
            database = copyfile(base, Path(directory) / "run.db")
            with closing(sqlite3.connect(database)) as connection:
                if columns:
                    names = ", ".join(columns)
                    connection.execute(f"CREATE INDEX learner_index ON orders ({names})")
                plan = [row[3] for row in connection.execute("EXPLAIN QUERY PLAN " + sql)]
                sample_ms = []
                for _ in range(samples):
                    start = perf_counter()
                    rows_returned = len(connection.execute(sql).fetchall())
                    sample_ms.append((perf_counter() - start) * 1000)

        return IndexObservation(
            plan=plan,
            explanation=_explain(plan, columns or [], scenario_id, rewrite_id),
            sample_ms=sample_ms,
            rows_returned=rows_returned,
        )


def _explain(
    plan: list[str], columns: list[str], scenario_id: str, rewrite_id: str | None
) -> str:
    detail = " ".join(plan)
    parts = []
    if "SCAN" in detail:
        target = "index" if "USING" in detail else "table"
        parts.append(f"SQLite performs a full {target} scan and checks each entry.")
    equality = [name for name in columns if f"{name}=?" in detail]
    if equality:
        parts.append(f"SQLite searches by equality on {', '.join(equality)}.")
    if "created_at>?" in detail:
        parts.append(
            "The range on created_at stops the search prefix: later index columns "
            "cannot narrow the search."
        )
        remaining = [name for name in ("region", "status") if name not in equality]
        if remaining:
            parts.append(f"SQLite checks {', '.join(remaining)} as a filter instead.")
    if "COVERING INDEX" in detail:
        parts.append("The index covers the query, so SQLite need not read the table.")
    elif "USING INDEX" in detail:
        parts.append("SQLite still needs table lookups for columns missing from the index.")
    if scenario_id == "like-function":
        if rewrite_id is None:
            parts.append("Applying lower() to region prevents a direct lookup by region.")
        else:
            parts.append("The fixture stores lowercase regions, so direct equality is equivalent.")
    if scenario_id == "read-write-cost":
        parts.append(
            "An index on customer_id can accelerate reads, but needs extra storage "
            "and maintenance on writes such as inserts and deletes."
        )
    parts.append("Timings are local samples, not benchmarks.")
    return " ".join(parts)
