# Indexes Lab Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add an interactive SQLite indexing lab with real query plans and guided experiments.

**Architecture:** The Index Lab owns a React scenario UI, FastAPI endpoints, a deterministic SQLite fixture, and a small query-plan interpreter. It runs only inside the Index Lab container.

**Tech Stack:** React, FastAPI, Pydantic, SQLite, Pytest.

---

### Task 1: Define Index Scenario Contracts

**Files:**
- Create: `labs/indexes/backend/app/index_contracts.py`
- Test: `labs/indexes/backend/tests/test_index_contracts.py`

- [ ] **Step 1: Define the request and observation shapes**

```python
from pydantic import BaseModel, Field


class IndexChoice(BaseModel):
    columns: list[str] = Field(min_length=1, max_length=3)


class ScenarioRunRequest(BaseModel):
    scenario_id: str
    index: IndexChoice | None = None
    rewrite_id: str | None = None
    samples: int = Field(default=5, ge=1, le=10)


class IndexObservation(BaseModel):
    plan: list[str]
    explanation: str
    sample_ms: list[float]
    rows_returned: int
```

- [ ] **Step 2: Verify the contracts compile**

```bash
cd labs/indexes/backend && python -m compileall app/index_contracts.py
```

Expected: exit code 0.

### Task 2: Test and Seed the Query Fixture

**Files:**
- Create: `labs/indexes/backend/app/seed.py`
- Test: `labs/indexes/backend/tests/test_seed.py`

- [ ] **Step 1: Write the fixture test**

```python
from app.seed import create_fixture_database


def test_fixture_is_deterministic_and_large_enough(tmp_path):
    first = create_fixture_database(tmp_path / "orders.db", row_count=2_000)
    second = create_fixture_database(tmp_path / "other.db", row_count=2_000)

    assert first == second
    assert first["orders"] == 2_000
    assert len(first["digest"]) == 64
```

- [ ] **Step 2: Run it and confirm failure**

```bash
cd labs/indexes/backend && pytest tests/test_seed.py -q
```

Expected: FAIL because `app.seed` does not exist.

- [ ] **Step 3: Implement the deterministic seed**

```python
import hashlib
import random
import sqlite3
from pathlib import Path


STATUSES = ("new", "paid", "shipped", "cancelled")
REGIONS = ("north", "south", "east", "west")


def create_fixture_database(path: Path, row_count: int = 100_000) -> dict:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    rng = random.Random(20251215)
    with sqlite3.connect(path) as connection:
        connection.execute(
            "CREATE TABLE orders "
            "(id INTEGER PRIMARY KEY, customer_id INTEGER, status TEXT, region TEXT, "
            "total_cents INTEGER, created_at TEXT)"
        )
        rows = [
            (
                i,
                rng.randint(1, 10_000),
                STATUSES[rng.randrange(len(STATUSES))],
                REGIONS[rng.randrange(len(REGIONS))],
                rng.randint(500, 100_000),
                f"2025-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}",
            )
            for i in range(1, row_count + 1)
        ]
        connection.executemany("INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?)", rows)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return {"orders": row_count, "digest": digest}
```

- [ ] **Step 4: Verify the test passes**

```bash
cd labs/indexes/backend && pytest tests/test_seed.py -q
```

Expected: `1 passed`.

### Task 3: Add Scenario Execution Through the Public API

**Files:**
- Create: `labs/indexes/backend/app/index_engine.py`
- Modify: `labs/indexes/backend/app/main.py`
- Test: `labs/indexes/backend/tests/test_index_engine.py`
- Test: `labs/indexes/backend/tests/test_scenarios_api.py`

- [ ] **Step 1: Write a failing composite-index test**

```python
from app.index_engine import IndexEngine


def test_composite_index_uses_equality_and_stops_at_range(tmp_path):
    engine = IndexEngine(tmp_path / "orders.db", row_count=2_000)
    result = engine.run(
        "composite-order",
        columns=["region", "status", "created_at"],
        samples=1,
    )

    plan = " ".join(result.plan)
    assert "USING COVERING INDEX" in plan
    assert "region" in result.explanation
    assert "created_at" in result.explanation
```

- [ ] **Step 2: Implement a closed scenario catalog and isolated execution database**

Create `IndexEngine` that maps six scenario IDs to fixed SQL strings, copies the seeded database to a temporary file, validates columns against the closed set `region`, `status`, `customer_id`, `created_at`, `total_cents`, creates only one selected index named `learner_index`, runs `EXPLAIN QUERY PLAN`, and measures the fixed query `samples` times. Raise `ValueError` for an unknown scenario or invalid index shape.

- [ ] **Step 3: Add the public endpoints**

```python
from fastapi import HTTPException

from app.index_contracts import IndexObservation, ScenarioRunRequest
from app.index_engine import IndexEngine

index_engine = IndexEngine()


@app.get("/api/scenarios")
def scenarios():
    return index_engine.catalog()


@app.post(
    "/api/scenarios/{scenario_id}/run",
    response_model=IndexObservation,
)
def run_scenario(scenario_id: str, request: ScenarioRunRequest):
    if scenario_id != request.scenario_id:
        raise HTTPException(status_code=422, detail="Scenario IDs do not match")
    try:
        return index_engine.run(
            scenario_id,
            request.index.columns if request.index else None,
            request.samples,
            request.rewrite_id,
        )
    except ValueError as cause:
        raise HTTPException(status_code=404, detail=str(cause)) from cause
```

- [ ] **Step 4: Verify engine and API tests**

```bash
cd labs/indexes/backend && pytest -q
```

Expected: all seed, engine, and API tests pass.

### Task 4: Build the Scenario UI

**Files:**
- Create: `labs/indexes/frontend/src/api.js`
- Create: `labs/indexes/frontend/src/components/PredictionPrompt.jsx`
- Create: `labs/indexes/frontend/src/components/PlanView.jsx`
- Modify: `labs/indexes/frontend/src/App.jsx`

- [ ] **Step 1: Add a browser test for the guided loop**

Test the UI with Playwright: select "Composite column order," choose `region/status/created_at`, submit a prediction, click Run, and expect plan text plus the explanation heading.

- [ ] **Step 2: Implement fetch and error handling**

```javascript
export async function runScenario(scenarioId, payload) {
  const response = await fetch(`./api/scenarios/${scenarioId}/run`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    const body = await response.json();
    throw new Error(body.detail ?? `HTTP ${response.status}`);
  }
  return response.json();
}
```

- [ ] **Step 3: Add plan, timing, prediction, and counterexample states**

The page must render one scenario selector, one prediction textarea, bounded index choices, a Run button, plan lines as code, all samples as an accessible table, and a written counterexample prompt. Loading and error states must be visible text.

- [ ] **Step 4: Build the frontend**

```bash
npm --prefix labs/indexes/frontend run build
```

Expected: Vite build succeeds.

- [ ] **Step 5: Commit**

```bash
git add labs/indexes
git commit -m "feat: add database index training lab"
```

