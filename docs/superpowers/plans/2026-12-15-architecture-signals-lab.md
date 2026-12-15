# AI & Software Architecture Signals Lab Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a live architecture-learning channel whose primary source is the public Dear Architects newsletter/archive.

**Architecture:** The lab independently parses approved public Dear Architects pages, normalizes issue/link metadata into local SQLite, and exposes cards where learners classify signals as pattern, tradeoff, or hype. Source attribution and original links are always retained.

**Tech Stack:** React, FastAPI, Pydantic, HTTPX, SQLite, BeautifulSoup, Pytest.

---

### Task 1: Define Architecture Signal Contracts

**Files:**
- Create: `labs/architecture-signals/backend/app/signal_contracts.py`
- Create: `labs/architecture-signals/backend/source_config.json`

- [ ] **Step 1: Define the public models**

```python
from typing import Literal

from pydantic import BaseModel, HttpUrl


class ArchitectureSignal(BaseModel):
    id: str
    issue_title: str | None
    issue_url: HttpUrl
    title: str
    url: HttpUrl
    source: str
    published_at: str | None
    fetched_at: str
    topics: list[str]
    categorization_confidence: float


class LearnerClassificationRequest(BaseModel):
    signal_id: str
    classification: Literal["pattern", "tradeoff", "hype"]


class LearnerClassificationResult(BaseModel):
    signal_id: str
    learner_classification: Literal["pattern", "tradeoff", "hype"]
    reference_classification: Literal["pattern", "tradeoff", "hype"]
    explanation: str
```

- [ ] **Step 2: Configure Dear Architects explicitly**

```json
{
  "primary_source": {
    "id": "dear-architects",
    "name": "Dear Architects",
    "home_url": "https://deararchitects.xyz/",
    "archive_url": "https://deararchitects.xyz/archive",
    "kind": "archive"
  },
  "allow_hosts": [
    "deararchitects.xyz",
    "www.deararchitects.xyz",
    "preview.mailerlite.io"
  ],
  "connect_timeout_seconds": 5,
  "read_timeout_seconds": 10,
  "max_issues": 20,
  "max_links_per_issue": 10
}
```

The allowlist limits which pages the adapter may fetch. It does not limit external HTTPS links shown as Dear Architects resource references; those links are displayed as metadata and are never fetched by the adapter.

- [ ] **Step 3: Compile contracts**

```bash
cd labs/architecture-signals/backend && python -m compileall app/signal_contracts.py
```

Expected: exit code 0.

### Task 2: Test Public Archive Parsing

**Files:**
- Create: `labs/architecture-signals/backend/app/archive_adapter.py`
- Test: `labs/architecture-signals/backend/tests/test_archive_adapter.py`
- Create: `labs/architecture-signals/backend/tests/fixtures/dear-architects-home.html`
- Create: `labs/architecture-signals/backend/tests/fixtures/dear-architects-archive.html`
- Create: `labs/architecture-signals/backend/tests/fixtures/dear-architects-issue.html`

- [ ] **Step 1: Write the failing archive test**

```python
from pathlib import Path

from app.archive_adapter import parse_archive


def test_archive_returns_recent_issue_previews_only():
    html = Path("tests/fixtures/dear-architects-archive.html").read_text()

    issues = parse_archive(
        html,
        archive_url="https://deararchitects.xyz/archive",
        allowed_hosts={"deararchitects.xyz", "preview.mailerlite.io"},
        max_issues=20,
    )

    assert issues
    assert len(issues) <= 20
    assert all(
        str(issue.url).startswith(
            ("https://deararchitects.xyz", "https://preview.mailerlite.io")
        )
        for issue in issues
    )
```

- [ ] **Step 2: Run and confirm failure**

```bash
cd labs/architecture-signals/backend && pytest tests/test_archive_adapter.py -q
```

Expected: FAIL because `app.archive_adapter` does not exist.

- [ ] **Step 3: Implement archive and issue parsing**

`parse_archive` resolves and deduplicates allowlisted preview URLs, ignoring fragments, and preserves the displayed issue title. `parse_issue` stores the normalized preview URL in `issue_url` and each external HTTPS resource link in `url`. The URL pair identifies a signal even when a title changes. Never fetch the resource links or save newsletter body HTML.

- [ ] **Step 4: Add a body-copy rejection test**

```python
def test_issue_parser_does_not_persist_full_newsletter_body():
    html = (
        '<article><p>subscriber prose</p>'
        '<a href="https://example.com">Useful public resource</a></article>'
    )
    parsed = parse_issue(html, "Issue 315", "https://deararchitects.xyz/p/315", max_links=10)
    serialized = [item.model_dump_json() for item in parsed]
    assert parsed[0].url.host == "example.com"
    assert all("subscriber prose" not in value for value in serialized)
```

The adapter may retain a short linked-item title but not newsletter prose.

- [ ] **Step 5: Verify adapter tests**

```bash
cd labs/architecture-signals/backend && pytest tests/test_archive_adapter.py -q
```

Expected: all archive and content-boundary tests pass.

### Task 3: Add Independent Storage and Freshness

**Files:**
- Create: `labs/architecture-signals/backend/app/store.py`
- Test: `labs/architecture-signals/backend/tests/test_store.py`

- [ ] **Step 1: Write stale-cache behavior tests**

```python
def test_failed_dear_architects_refresh_preserves_last_issue(store):
    cards = parse_issue(
        '<a href="https://example.org/queues">Queues</a>',
        "Issue 315", "https://deararchitects.xyz/p/315",
        max_links=10, fetched_at="2026-12-15T01:00:00Z",
    )
    store.replace_signals(cards, observed_at="2026-12-15T01:00:00Z")
    store.mark_stale("dear-architects", "timeout", observed_at="2026-12-15T02:00:00Z")
    assert store.list_signals() == cards
    assert store.get_status("dear-architects").state == "stale"
```

- [ ] **Step 2: Implement lab-local SQLite**

Write source status, replace signals, and read the resulting snapshot in one SQLite transaction. On partial success, keep cached cards only for failed or skipped `issue_url` values in the current archive, in archive order and with original fetch timestamps. A failed archive or no usable previews changes only source status.

- [ ] **Step 3: Verify storage behavior**

```bash
cd labs/architecture-signals/backend && pytest tests/test_store.py -q
```

Expected: all tests pass.

### Task 4: Add Topic Classification and Reference Explanations

**Files:**
- Create: `labs/architecture-signals/backend/app/classification.py`
- Test: `labs/architecture-signals/backend/tests/test_classification.py`

- [ ] **Step 1: Write the rule-based category tests**

```python
def test_agentic_title_is_classified_as_ai_architecture():
    result = classify_topic("From microservices to AI agents")
    assert "AI application architecture" in result.topics
    assert result.confidence >= 0.7
```

- [ ] **Step 2: Implement explicit rules and reference explanations**

Use keyword groups for AI architecture, data platforms, distributed systems, platform engineering, sociotechnical architecture, and governance. Unknown titles return `"Software architecture"` with low confidence. Reference pattern/tradeoff/hype explanations are tied to curated scenario IDs and never imply that Dear Architects made that classification.

- [ ] **Step 3: Verify classification tests**

```bash
cd labs/architecture-signals/backend && pytest tests/test_classification.py -q
```

Expected: all tests pass.

### Task 5: Add Channel and Classification APIs

**Files:**
- Create: `labs/architecture-signals/backend/app/refresh.py`
- Modify: `labs/architecture-signals/backend/app/main.py`
- Test: `labs/architecture-signals/backend/tests/test_signal_api.py`

- [ ] **Step 1: Add explicit endpoints**

Stream only HTTPS archive and preview responses on configured hosts, without following redirects. Check status and HTML content type before reading. Enforce a 25-second shared deadline, checking before and after each chunk, with reads capped at one second and the remaining budget. Stop at 2 MiB per response. Retry once only for connect errors, timeouts, or HTTP 502–504. Limit each refresh to 20 issues and 10 links per issue, or lower configured limits. Count each failed or skipped preview as a warning.

```python
from fastapi import HTTPException, Query

from app.classification import compare_classification
from app.signal_contracts import LearnerClassificationRequest, RefreshResult
from app.refresh import refresh_archive
from app.store import SignalStore

store = SignalStore.from_environment()


@app.get("/api/signals")
def architecture_signals(topic: str | None = Query(default=None, max_length=50)):
    return store.list_signals(topic=topic)


@app.get("/api/refresh-status")
def architecture_refresh_status():
    return store.get_status("dear-architects")


@app.post("/api/refresh")
def architecture_refresh() -> RefreshResult:
    return refresh_archive(store)


@app.post("/api/classifications")
def classify(request: LearnerClassificationRequest):
    signal = store.get_signal(request.signal_id)
    if signal is None:
        raise HTTPException(status_code=404, detail="Signal not found")
    return compare_classification(signal.id, request.classification, signal.title)
```

- [ ] **Step 2: Add API tests for public behavior**

Verify that slow or oversized streams close promptly, partial refreshes match by preview URL even across title changes, `topic` filters results, classification uses the latest stored title and returns a disclaimer, and no endpoint returns subscriber-only body text.

- [ ] **Step 3: Verify all backend tests**

```bash
cd labs/architecture-signals/backend && pytest -q
```

Expected: all parser, store, classification, and API tests pass.

### Task 6: Build the Dear Architects Learning Channel

**Files:**
- Create: `labs/architecture-signals/frontend/src/components/ArchitectureSignalCard.jsx`
- Create: `labs/architecture-signals/frontend/src/components/ClassificationPrompt.jsx`
- Create: `labs/architecture-signals/frontend/src/components/FreshnessBanner.jsx`
- Modify: `labs/architecture-signals/frontend/src/App.jsx`

- [ ] **Step 1: Render source attribution**

Every card visibly says `Dear Architects`, includes the original issue preview URL, shows age/fetch time, and links onward without reproducing newsletter body text.

- [ ] **Step 2: Add the learner classification loop**

Learners choose pattern, tradeoff, or hype, submit it, and see a reference classification plus explanation. The UI includes a disclaimer: "Educational reference, not the original author's classification."

- [ ] **Step 3: Add a browser smoke test**

Load deterministic fixture cards, filter to `AI application architecture`, classify one card as `tradeoff`, and expect the reference explanation. Then simulate stale refresh status and verify the banner while cards remain visible.

- [ ] **Step 4: Verify and commit**

```bash
npm --prefix labs/architecture-signals/frontend run build
git add labs/architecture-signals
git commit -m "feat: add architecture signal training lab"
```

