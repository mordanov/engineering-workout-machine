# AI Architecture Faculty Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the RetailPulse capstone lab for making and inspecting governed data-platform architecture tradeoffs.

**Architecture:** A React decision canvas posts validated choices to a lab-local FastAPI scoring engine, which returns structured diagram data, scores, satisfied requirements, and explanations.

**Tech Stack:** React, FastAPI, Pydantic, Pytest, optional client-side Mermaid renderer.

---

### Task 1: Define Architecture Contracts

**Files:**
- Create: `labs/ai-architecture/backend/app/architecture_contracts.py`

- [ ] **Step 1: Define choices, requirements, scorecard, and diagram nodes**

```python
from typing import Literal

from pydantic import BaseModel, Field


Concern = Literal[
    "batch_ingestion", "stream_ingestion", "raw_storage", "processing",
    "analytical_serving", "feature_serving", "model_serving",
    "governance", "observability",
]


class ArchitectureChoice(BaseModel):
    concern: Concern
    option: str


class ArchitectureRunRequest(BaseModel):
    scenario_id: str
    choices: list[ArchitectureChoice] = Field(min_length=1, max_length=9)


class RequirementResult(BaseModel):
    requirement: str
    status: Literal["satisfied", "partial", "violated"]
    explanation: str


class DiagramNode(BaseModel):
    id: str
    label: str
    group: str


class ArchitectureObservation(BaseModel):
    nodes: list[DiagramNode]
    edges: list[tuple[str, str]]
    scores: dict[Literal["cost", "latency", "reliability", "governance", "complexity"], int]
    requirements: list[RequirementResult]
    tradeoffs: list[str]
```

- [ ] **Step 2: Compile the contract**

```bash
cd labs/ai-architecture/backend && python -m compileall app/architecture_contracts.py
```

Expected: exit code 0.

### Task 2: Test Architecture Scoring

**Files:**
- Create: `labs/ai-architecture/backend/app/scoring.py`
- Test: `labs/ai-architecture/backend/tests/test_scoring.py`

- [ ] **Step 1: Write the failing quality-attribute test**

```python
from app.architecture_contracts import ArchitectureChoice
from app.scoring import score_architecture


def test_governed_streaming_platform_satisfies_freshness_and_lineage():
    choices = [
        ArchitectureChoice(concern="batch_ingestion", option="managed-batch"),
        ArchitectureChoice(concern="stream_ingestion", option="event-stream"),
        ArchitectureChoice(concern="raw_storage", option="lake"),
        ArchitectureChoice(concern="governance", option="catalog-lineage"),
        ArchitectureChoice(concern="observability", option="pipeline-slis"),
    ]

    result = score_architecture("fresh-governed", choices)

    requirements = {item.requirement: item.status for item in result.requirements}
    assert requirements["Fresh demand signals"] == "satisfied"
    assert requirements["Traceable datasets"] == "satisfied"
    assert result.scores["latency"] >= 70
```

- [ ] **Step 2: Run and confirm failure**

```bash
cd labs/ai-architecture/backend && pytest tests/test_scoring.py -q
```

Expected: FAIL because `app.scoring` does not exist.

- [ ] **Step 3: Implement an explicit option-effects table**

Create one dictionary keyed by every allowed option. Each entry contains numeric deltas for the five scores and a set of requirement contributions. Validate missing concerns against the scenario's required concerns. Build nodes from concerns and a fixed flow graph. Produce explanations from the option metadata; do not use a hidden or nondeterministic model.

- [ ] **Step 4: Verify scoring tests**

```bash
cd labs/ai-architecture/backend && pytest tests/test_scoring.py -q
```

Expected: all scoring tests pass.

### Task 3: Expose Six Guided Scenarios

**Files:**
- Create: `labs/ai-architecture/backend/app/scenarios.py`
- Modify: `labs/ai-architecture/backend/app/main.py`
- Test: `labs/ai-architecture/backend/tests/test_architecture_api.py`

- [ ] **Step 1: Define six scenario catalogs**

Each scenario contains an objective, context, required concerns, a prediction question, a baseline choice list, a counterexample, and source-independent explanations. The IDs are `batch-mvp`, `fresh-demand`, `lean-serving`, `governed`, `recovery`, and `cost-reduction`.

- [ ] **Step 2: Add the endpoints**

```python
from fastapi import HTTPException

from app.architecture_contracts import ArchitectureObservation, ArchitectureRunRequest
from app.scenarios import get_catalog, score_scenario


@app.get("/api/scenarios")
def architecture_scenarios():
    return get_catalog()


@app.post(
    "/api/scenarios/{scenario_id}/run",
    response_model=ArchitectureObservation,
)
def run_architecture(scenario_id: str, request: ArchitectureRunRequest):
    if scenario_id != request.scenario_id:
        raise HTTPException(status_code=422, detail="Scenario IDs do not match")
    try:
        return score_scenario(scenario_id, request.choices)
    except ValueError as cause:
        raise HTTPException(status_code=422, detail=str(cause)) from cause
```

- [ ] **Step 3: Run API tests**

```bash
cd labs/ai-architecture/backend && pytest -q
```

Expected: all tests pass.

### Task 4: Build the Decision Canvas

**Files:**
- Create: `labs/ai-architecture/frontend/src/components/DecisionCanvas.jsx`
- Create: `labs/ai-architecture/frontend/src/components/Scorecard.jsx`
- Create: `labs/ai-architecture/frontend/src/components/ArchitectureDiagram.jsx`
- Modify: `labs/ai-architecture/frontend/src/App.jsx`

- [ ] **Step 1: Add a browser smoke test**

Select the `fresh-demand` scenario, choose the `event-stream` and `catalog-lineage` options, enter a prediction, run, and expect requirement rows plus a diagram with the chosen components.

- [ ] **Step 2: Implement the diagram from validated data**

Render nodes and edges as accessible HTML/CSS or SVG. Do not concatenate untrusted text into Mermaid source. Use deterministic node positions and include a textual list of the same architecture.

- [ ] **Step 3: Render scores and tradeoffs**

Every score is shown numerically and with explanatory text. Partial and violated requirements remain visible; they are not collapsed into a single passing badge.

- [ ] **Step 4: Verify and commit**

```bash
npm --prefix labs/ai-architecture/frontend run build
git add labs/ai-architecture
git commit -m "feat: add AI architecture faculty lab"
```

