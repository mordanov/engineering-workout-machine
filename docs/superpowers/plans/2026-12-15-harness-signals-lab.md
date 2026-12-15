# Harness Engineering Signals Lab Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a live, source-attributed channel for AI coding-agent and harness engineering signals.

**Architecture:** A lab-local FastAPI adapter reads an explicit allowlist of public pages/feeds, normalizes plain-text metadata, stores last-known-good records in lab-local SQLite, and serves a React channel with freshness and source errors visible.

**Tech Stack:** React, FastAPI, Pydantic, HTTPX, SQLite, BeautifulSoup, Pytest.

---

### Task 1: Define the Signal Contract and Source Configuration

**Files:**
- Create: `labs/harness-signals/backend/app/signal_contracts.py`
- Create: `labs/harness-signals/backend/source_config.json`

- [ ] **Step 1: Define normalized signals and refresh status**

```python
from typing import Literal

from pydantic import BaseModel, Field, HttpUrl


class Signal(BaseModel):
    id: str
    title: str
    url: HttpUrl
    source: str
    published_at: str | None
    fetched_at: str
    excerpt: str
    topics: list[str]
    confidence: float


class SourceStatus(BaseModel):
    source: str
    state: Literal["fresh", "stale", "unavailable"]
    fetched_at: str | None
    error: str | None = None
    warning_count: int = Field(default=0, ge=0)


class RefreshResult(BaseModel):
    signals: list[Signal]
    sources: list[SourceStatus]
```

- [ ] **Step 2: Add the explicit primary source configuration**

```json
{
  "sources": [
    {
      "id": "learn-harness-engineering",
      "name": "Learn Harness Engineering",
      "url": "https://walkinglabs.github.io/learn-harness-engineering/en/",
      "kind": "html-links"
    }
  ],
  "allow_hosts": [
    "walkinglabs.github.io"
  ],
  "connect_timeout_seconds": 5,
  "read_timeout_seconds": 10,
  "max_items_per_source": 30
}
```

Optional linked sources may be added only by a separate reviewed configuration change.

- [ ] **Step 3: Compile the contracts**

```bash
cd labs/harness-signals/backend && python -m compileall app/signal_contracts.py
```

Expected: exit code 0.

### Task 2: Test and Implement Safe HTML Ingestion

**Files:**
- Create: `labs/harness-signals/backend/app/source_adapter.py`
- Test: `labs/harness-signals/backend/tests/test_source_adapter.py`
- Create: `labs/harness-signals/backend/tests/fixtures/harness-home.html`

- [ ] **Step 1: Write a failing fixture parser test**

```python
from pathlib import Path

from app.source_adapter import parse_html_links


def test_parser_emits_only_allowed_plain_text_links():
    html = Path("tests/fixtures/harness-home.html").read_text()

    signals = parse_html_links(
        html,
        source="Learn Harness Engineering",
        base_url="https://walkinglabs.github.io/learn-harness-engineering/en/",
        allowed_hosts={"walkinglabs.github.io"},
        fetched_at="2026-12-15T00:00:00Z",
    )

    assert signals
    assert all("<script" not in item.excerpt for item in signals)
    assert all(str(item.url).startswith("https://walkinglabs.github.io") for item in signals)
```

- [ ] **Step 2: Run it and confirm failure**

```bash
cd labs/harness-signals/backend && pytest tests/test_source_adapter.py -q
```

Expected: FAIL because `app.source_adapter` does not exist.

- [ ] **Step 3: Implement ingestion**

Use `BeautifulSoup(html, "html.parser")`, collect `a[href]` elements with non-empty text, resolve relative links with `urljoin`, allow only configured HTTPS hosts, deduplicate by normalized URL, truncate plain text to 500 characters, produce deterministic SHA-256 IDs from source and URL, and never persist element markup.

- [ ] **Step 4: Verify parser tests**

```bash
cd labs/harness-signals/backend && pytest tests/test_source_adapter.py -q
```

Expected: all parser tests pass.

### Task 3: Persist Last-Known-Good Data

**Files:**
- Create: `labs/harness-signals/backend/app/store.py`
- Test: `labs/harness-signals/backend/tests/test_store.py`

- [ ] **Step 1: Write a refresh-failure test**

```python
from app.signal_contracts import SourceStatus
from app.store import SignalStore


def test_failed_refresh_preserves_previous_signals(tmp_path):
    store = SignalStore(tmp_path / "signals.db")
    store.replace_source("harness", ["old-signal"])

    store.record_source_failure("harness", SourceStatus(
        source="harness",
        state="stale",
        fetched_at=None,
        error="timeout",
    ))

    assert store.list_signals() == ["old-signal"]
    assert store.get_source("harness").state == "stale"
```

- [ ] **Step 2: Implement SQLite transactions**

Create `signals` and `source_status` tables. A successful source refresh replaces that source's rows in one transaction. A failed refresh updates only source status. Do not delete old rows before parsing has completed.

- [ ] **Step 3: Verify store tests**

```bash
cd labs/harness-signals/backend && pytest tests/test_store.py -q
```

Expected: all cache-retention tests pass.

### Task 4: Add Refresh and Query APIs

**Files:**
- Create: `labs/harness-signals/backend/app/refresh.py`
- Modify: `labs/harness-signals/backend/app/main.py`
- Test: `labs/harness-signals/backend/tests/test_signal_api.py`

- [ ] **Step 1: Add the public endpoints**

```python
from fastapi import Query

from app.refresh import refresh_sources
from app.store import SignalStore

store = SignalStore.from_environment()


@app.get("/api/signals")
def signals(topic: str | None = Query(default=None)):
    return store.list_normalized(topic=topic)


@app.get("/api/refresh-status")
def refresh_status():
    return store.list_source_statuses()


@app.post("/api/refresh")
def refresh():
    return refresh_sources(store)
```

- [ ] **Step 2: Add bounded HTTP retrieval**

Use `httpx.Client(follow_redirects=False, timeout=Timeout(...))` and reject every redirect. Retry once with the same timeout only for `ConnectError`, `TimeoutException`, or HTTP 502/503/504. Count malformed items in `SourceStatus.warning_count` for the last successful fetch. A whole-page transport or parse failure preserves that fetch and its warnings.

- [ ] **Step 3: Verify API behavior with a mocked transport**

Cover fresh success, one source failure preserving data, stale status, host rejection, and malformed item continuation.

- [ ] **Step 4: Run tests**

```bash
cd labs/harness-signals/backend && pytest -q
```

Expected: all ingestion and API tests pass.

### Task 5: Build the Signal Channel UI

**Files:**
- Create: `labs/harness-signals/frontend/src/components/SignalCard.jsx`
- Create: `labs/harness-signals/frontend/src/components/SourceStatus.jsx`
- Create: `labs/harness-signals/frontend/src/components/TopicFilters.jsx`
- Modify: `labs/harness-signals/frontend/src/App.jsx`

- [ ] **Step 1: Render source transparency**

Each card shows title, source, fetched time, publication time or "unknown," topics, confidence, plain-text excerpt, and original link. Never render source HTML.

- [ ] **Step 2: Render partial failure and stale states**

The page must keep showing cached cards while a failed source is marked stale with an explicit cause category. A refresh-in-progress state disables duplicate refresh requests without disabling browsing.

- [ ] **Step 3: Add the learner interaction**

Offer topic filters, age filters, a compare selection limited to three cards, and a rule-based "why it matters" explanation. Add a browser smoke test against the deterministic fixture mode.

- [ ] **Step 4: Verify and commit**

```bash
npm --prefix labs/harness-signals/frontend run build
git add labs/harness-signals
git commit -m "feat: add harness engineering signals lab"
```

