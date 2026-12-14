# Technology Training Labs Design

## Summary

Build five small, interactive training applications for intermediate software engineers:

1. Index Lab
2. AI Architecture Faculty
3. Cache Lab
4. Harness Engineering Signals
5. AI & Software Architecture Signals

The suite uses independent lab applications behind one local Nginx gateway. Each lab is independently runnable and owns its frontend, Python API, data, tests, and container image. The labs share deployment and UX conventions, but do not import one another's code or depend on one another at runtime.

The primary learning method is a guided experiment:

1. Predict the outcome.
2. Change one meaningful variable.
3. Run the scenario.
4. Observe evidence.
5. Read the explanation.
6. Try a counterexample.

The training goal is engineering intuition. The suite is not intended to be a production platform, analytics product, or unconstrained sandbox.

## Approved Direction

Three approaches were considered:

- **A. Shared portal:** one frontend and one backend containing five modules.
- **B. Independent micro-apps:** one deployable frontend/backend unit per lab.
- **C. Frontend simulator:** React simulations with a small Python feed proxy.

**B was selected.** It provides the independence and deployment realism needed for this training exercise. The cost is more repeated infrastructure, but that duplication is controlled through explicit conventions and shared documentation rather than shared runtime code.

## Walking Skeleton

The first implementation milestone must prove the complete architecture before lab behavior is added.

### Happy Path

1. A learner opens the Nginx launcher.
2. The learner selects the Indexes Lab.
3. Nginx routes `/indexes/api/demo` to the Indexes Lab API.
4. The API calls a `LessonRepository.get_demo()` seam.
5. The repository returns a hardcoded lesson.
6. The API returns `{"id": "indexes", "ready": true}`.
7. The lab UI renders an "Indexes lab ready" card.

The same path is repeated for the other four labs.

### Seams

Each lab must expose:

- `GET /api/health` with a stable health schema.
- `GET /api/demo` returning hardcoded readiness metadata.
- A UI contract that reads its API base URL from the lab's own path prefix.
- A `LessonRepository` seam so lesson storage can be changed without rewriting the HTTP layer.

Nginx is the only public port. It routes path prefixes to lab containers.

### Skeleton Acceptance Test

After `docker compose up`:

- The launcher and all five lab URLs respond.
- Each `/lab/api/health` endpoint returns HTTP 200.
- Each lab renders its distinct "ready" response.
- The skeleton works without external network access.

No index simulation, cache simulation, architecture scoring, or live feed parsing belongs in this milestone.

## Architecture

### Public Topology

Six containers run locally:

1. Nginx launcher/gateway.
2. Index Lab.
3. AI Architecture Faculty.
4. Cache Lab.
5. Harness Engineering Signals.
6. AI & Software Architecture Signals.

Each lab image contains:

- A production-built React application.
- A FastAPI application.
- Lab-local fixtures or data.
- Its own Dockerfile and dependency manifests.
- Its own tests.

For production-like local use, Nginx proxies each lab prefix to that lab's FastAPI service. The lab FastAPI app serves both its own static React assets and its `/api` routes. In development, a lab can run its React and FastAPI processes independently on local ports.

### Independence Rules

- A lab must not import another lab's source code.
- A lab must not call another lab at runtime.
- A lab must start independently with only its own dependencies.
- A lab may use local files or a lab-local SQLite database.
- Shared conventions are documented templates, not a common runtime package.
- Failure in one lab must not make the launcher or other labs unavailable.

### Gateway Routes

```text
/                       launcher
/indexes/               Index Lab UI
/indexes/api/           Index Lab API
/ai-architecture/       AI Architecture Faculty UI
/ai-architecture/api/   AI Architecture Faculty API
/cache/                 Cache Lab UI
/cache/api/             Cache Lab API
/harness-signals/       Harness Engineering Signals UI
/harness-signals/api/   Harness Engineering Signals API
/architecture-signals/  AI & Software Architecture Signals UI
/architecture-signals/api/ AI & Software Architecture Signals API
```

The path prefixes and route table are explicit Nginx configuration.

## Common Learner Experience

Every lab has a recognizable frame:

- Lab title and objective.
- Scenario position, such as "Scenario 2 of 6."
- A prediction prompt.
- A small, bounded set of controls.
- A run action.
- One primary visualization.
- An observation table with named measurements.
- An explanation of why the outcome occurred.
- A counterexample or retry prompt.
- A path back to the launcher.

Learner progress is local to the browser. There are no accounts, profiles, or cross-device synchronization.

### Accessibility

- All controls have accessible labels.
- Keyboard navigation works for prediction, run, and scenario selection.
- Observations are presented as text in addition to color or animation.
- Motion is optional and must not be required to understand a result.
- Live-source failures use explicit text states rather than color alone.

## Lab 1: Index Lab

### Objective

Teach how B-tree indexes affect equality searches, column ordering, ranges, covering queries, and common predicate anti-patterns.

### Dataset

A deterministic, seeded SQLite database represents order history with fields including:

- order ID
- customer ID
- status
- region
- total
- creation timestamp

The fixture is large enough to make plan differences visible while remaining fast on a typical laptop.

### Scenarios

At least these guided scenarios are required:

1. Full table scan versus a single-column index.
2. Composite index order with equality and range predicates.
3. The range condition stopping use of later index columns.
4. A covering index avoiding table access.
5. A `LIKE`, function, or type-conversion anti-pattern that prevents efficient access.
6. The read benefit and write/storage cost of an index.

### Interaction

The learner chooses a preset query and a small set of index options. The learner may also choose an offered predicate rewrite where relevant. Arbitrary SQL execution is not in scope.

### Observations

The result includes:

- SQLite `EXPLAIN QUERY PLAN` detail.
- A human explanation of the plan.
- Sample execution times.
- The selected/indexed columns.
- An estimated or instrumented scan measure.
- A visual B-tree access illustration when applicable.

Timings are labeled as local learning samples, not benchmark claims.

### Teaching Principle

Index value follows the access pattern, predicate types, and column order. An index is not intrinsically "good"; it trades additional write and storage work for specific read patterns.

## Lab 2: AI Architecture Faculty

### Capstone Task

Design **RetailPulse**, a governed platform that combines:

- Daily batch sales extracts.
- Real-time clickstream events.
- Slowly changing customer and product dimensions.

RetailPulse must support:

- Scheduled model training and evaluation.
- Low-latency demand forecasts.
- Business intelligence queries.
- Data lineage and governance.
- Reproducible backfills.
- Operational observability.

### Interaction

The learner selects one approach for each architecture concern:

- Batch ingestion.
- Stream ingestion.
- Raw storage.
- Transformation and orchestration.
- Analytical serving.
- Online feature serving.
- Model serving.
- Governance and lineage.
- Observability and recovery.

The available options are intentionally constrained to a small number of teachable tradeoffs.

### Scenarios

At least these guided scenarios are required:

1. Batch-only minimum viable platform.
2. Streaming added to support fresh demand signals.
3. Serving forecasts without a separate online feature store.
4. Adding lineage and governed datasets.
5. Recovering from a bad batch and replaying an event backlog.
6. Reducing cost after observing workload patterns.

### Observations

Each decision run produces:

- An architecture diagram generated from structured component selections.
- A requirement-to-choice matrix.
- Scores for cost, latency, reliability, governance, and operational complexity.
- Unsatisfied or partially satisfied requirements.
- A written tradeoff explanation.

Scores are transparent and rule-based. They are not presented as universal architecture truth.

### Teaching Principle

Architecture responds to explicit quality attributes and workload constraints. Fashionable components are not evidence of a valid design.

## Lab 3: Cache Lab

### Objective

Teach how cache behavior changes under synchronized expiry and how common stampede-prevention strategies trade freshness, latency, and complexity.

### Strategies

The learner can compare:

- No protection.
- Single-writer cache lock.
- Stale-while-revalidate.
- TTL jitter.
- Proactive refresh.
- Optional rate limiting.

### Inputs

Controls include:

- Request concurrency.
- Cache TTL.
- Backend latency.
- Number of hot keys.
- Strategy.
- Whether stale data is acceptable.

Inputs are bounded to prevent expensive simulation.

### Scenarios

At least these guided scenarios are required:

1. A stampede after identical TTL expiration.
2. A single writer reducing backend load.
3. Stale-while-revalidate preserving latency at the cost of temporary staleness.
4. TTL jitter desynchronizing expirations.
5. A failed lock owner or delayed refresh.
6. A non-cacheable query or penetration workload.

### Observations

The lab displays:

- A request timeline with cache and backend events.
- Cache hits, misses, stale responses, and backend calls.
- p50 and p95 response latency.
- Stampede count.
- Current cache state.
- Backend peak concurrency.

The simulation uses discrete scenario time and a deterministic seed.

### Teaching Principle

The best strategy depends on freshness tolerance and backend capacity. A high cache hit ratio alone does not prove a strategy is safe.

## Lab 4: Harness Engineering Signals

### Purpose

Follow recent AI coding-agent engineering trends through a live, source-attributed learning channel.

### Primary Starting Point

The configured source begins with:

- `https://walkinglabs.github.io/learn-harness-engineering/en/`
- Public sources linked from that course where a stable page or feed is available.

The source configuration is explicit in the repository. A source is not silently added.

### Signal Model

A normalized signal includes:

- ID.
- Title.
- Original URL.
- Source name.
- Publication date if available.
- Fetch time.
- Source excerpt or metadata-derived summary.
- Topic labels.
- Categorization confidence.
- The fetch result for that source.

The application must not invent publication dates or claim that a page changed when no timestamp exists.

### Categories

The learner can filter and compare:

- Constraints and environment design.
- State and context management.
- Verification and stopping criteria.
- Control loops.
- Observability and debugging.
- Tooling and agent harnesses.

### Interaction

The learner can:

- Refresh the channel.
- Filter by topic and age.
- Compare a small set of signals.
- Open original source links.
- Read a rule-based "why it matters" explanation.

No LLM API is required to generate content.

## Lab 5: AI & Software Architecture Signals

### Purpose

Follow current AI and software architecture trends through a second live channel focused on architectural practice.

### Primary Source

The primary source is:

- `https://deararchitects.xyz`
- Its public newsletter archive.

Every issue and linked item remains attributed to its original source. The application should index metadata and links, not copy subscriber-only newsletter content.

Additional public feeds may be optional configuration, but `deararchitects.xyz` remains the visible primary source.

### Interaction

The learner can filter:

- AI application architecture.
- Data platforms.
- Distributed systems.
- Platform engineering.
- Sociotechnical architecture.
- Governance and decision practices.

For each signal, the learner may classify it as a pattern, tradeoff, or hype, then compare with a reference explanation.

The classification is educational; it must not be represented as the source author's judgment.

## Live Source Adapter Design

Both signal labs own separate adapters and caches. They do not share a crawler or source database.

### Retrieval

- Use a URL allowlist from local source configuration.
- Set explicit connect and read timeouts.
- Use a small bounded retry policy only for transient failures.
- Respect response status and content type.
- Normalize plain-text metadata.
- Never embed raw source HTML in React.
- Never execute source scripts.

### Caching and Freshness

- Store the last successful normalized source result in lab-local SQLite.
- Store fetch time separately from publication time.
- Mark cached data as fresh, stale, or unavailable.
- Show partial source failures instead of replacing the entire cache.
- Retain a deterministic fixture mode for automated tests.

### Refresh Failure

If a refresh fails:

1. Preserve last-known-good data.
2. Mark the result stale.
3. Expose the failing source and error category.
4. Do not return a misleading success-shaped response.
5. Continue displaying other successful sources.

## API Shape

Each lab may expose its own endpoints, but all APIs follow these common principles:

- JSON responses with a stable versioned shape.
- Field-level validation errors with HTTP 422.
- Explicit 404 for unknown scenarios.
- Explicit 5xx for an internal failure with a request/correlation identifier.
- Bounded simulation inputs.
- No broad exception handler that converts failures into success.
- Health endpoints that do not call external feeds.

Suggested common endpoints:

```text
GET  /api/health
GET  /api/demo
GET  /api/scenarios
GET  /api/scenarios/{scenario_id}
POST /api/scenarios/{scenario_id}/run
```

Signal labs additionally expose:

```text
GET  /api/signals
GET  /api/refresh-status
POST /api/refresh
```

## Error Handling

- Unknown scenario: HTTP 404.
- Invalid input: HTTP 422 with field-level detail.
- Simulation limit exceeded: HTTP 422 with the allowed range.
- Internal simulation failure: HTTP 500 with a correlation ID and server-side log.
- Source timeout: cached data remains visible and the source is marked stale.
- Malformed single feed item: skip that item, retain other valid items, and expose the warning count.
- Malformed whole response: fail that source refresh without discarding older successful data.
- Unavailable lab: Nginx/gateway health display marks only that lab unavailable.

## Testing

### Unit Tests

Each lab owns focused unit tests:

- Index Lab: query-plan parsing and index-scenario definitions.
- AI Architecture Faculty: decision scoring and violated-requirement reporting.
- Cache Lab: timeline determinism and strategy semantics.
- Signal Labs: parser normalization, feed failures, freshness, and cache retention.

### Contract Tests

For every lab:

- Scenario/catalog shape.
- Validation behavior.
- Health endpoint behavior.
- Bounded result behavior.

For signal labs:

- Refresh from deterministic fixtures.
- Partial-source success.
- Last-known-good fallback.
- Visible stale state.

### Browser Smoke Tests

One scenario per lab proves:

1. Navigate from launcher to lab.
2. Choose a preset.
3. Make a prediction.
4. Run the scenario.
5. Observe a rendered visualization and explanation.

### Deployment Smoke Test

`docker compose up` starts the suite and verifies:

- All six services report healthy.
- Every public route returns the expected UI shell.
- Every public API health route returns HTTP 200.
- No external source is required for initial application startup.

## Definition of Done

The suite is complete when:

- Five independent React + FastAPI applications run behind one Nginx gateway.
- Every lab offers at least three guided, interactive scenarios.
- Every scenario provides prediction, interaction, observations, explanation, and a counterexample.
- Index Lab uses real SQLite plans.
- Cache Lab exposes a deterministic request timeline.
- AI Architecture Faculty produces an inspectable architecture and transparent requirement tradeoffs.
- Harness Engineering Signals refreshes from its configured live sources.
- AI & Software Architecture Signals uses `deararchitects.xyz` as its primary live source.
- Live channels visibly degrade to last-known-good cached data.
- No learner accounts, paid services, or external AI API keys are required.
- A newcomer can start all services with one documented Docker Compose command.

## Out of Scope

- Authentication or authorization.
- Learner accounts and cross-device progress.
- Arbitrary SQL execution.
- A general-purpose architecture modeling editor.
- A production-grade cache service.
- Production Kubernetes or cloud deployment.
- Paid content ingestion.
- Scraping subscriber-only content.
- Autonomous LLM-generated news summaries.
- A universal architecture scoring model.

## Open Implementation Choices

These choices are intentionally deferred to the implementation plan rather than left undefined in the specification:

- The specific React build/test toolchain.
- The exact FastAPI dependency versions.
- Docker base image versions.
- Browser test runner.
- The precise feed/archive parsing library.
- Which optional secondary public feeds are enabled for lab 4.
- Whether Mermaid is rendered client-side or represented directly from validated architecture data.

Each deferred choice must preserve the approved architecture and acceptance criteria.
