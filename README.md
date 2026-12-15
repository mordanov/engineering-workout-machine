# Technology Training Labs

## Start

```bash
docker compose up --build
```

Open [http://localhost:8080](http://localhost:8080).

The launcher starts independently. If a lab is unavailable, its UI and API return a plain-text `503` naming the lab. Other labs and the launcher remain accessible.

Once all services are healthy, run the public-route smoke suite in a second terminal:

```bash
./scripts/smoke-suite.sh
```

With the stack down, run `./scripts/test-gateway-isolation.sh` to check the launcher with no labs, verify Index Lab works while Cache Lab is unavailable, then start the remaining labs and run the smoke suite. The script runs `docker compose down` on exit, preserving named volumes.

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
