# Technology Training Labs

## Start

```bash
docker compose up --build
```

Open [http://localhost:8080](http://localhost:8080).

While Compose is running, open a second terminal in the project directory and run the public-route smoke suite:

```bash
./scripts/smoke-suite.sh
```

## Labs

- **Index Lab** — explores query plans and index tradeoffs.
- **AI Architecture Faculty** — compares architecture decisions against quality attributes and constraints.
- **Cache Lab** — demonstrates cache strategies through a deterministic request timeline.
- **Harness Engineering Signals** — presents AI engineering signals and freshness-aware signal handling.
- **AI & Software Architecture Signals** — presents architecture signals and Dear Architects channel content.

Each lab is independently buildable and runnable with its own React frontend, FastAPI backend, Dockerfile, fixtures, data, and tests. For independent local development, work within `labs/<lab>/frontend` or `labs/<lab>/backend`; the Docker Compose gateway is not required.

The `harness_signals_data` and `architecture_signals_data` named volumes persist signal-lab data across container restarts.

## Stop

```bash
docker compose down
```

Remove the named volumes as well for a full cached-state reset:

```bash
docker compose down -v
```
