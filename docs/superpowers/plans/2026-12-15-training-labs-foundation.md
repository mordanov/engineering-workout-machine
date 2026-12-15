# Training Labs Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the walking skeleton and local deployment foundation for five independent React/FastAPI labs behind one Nginx gateway.

**Architecture:** Six Docker services: one public Nginx launcher and five lab images. Each lab owns a React production build, FastAPI service, source, fixtures, and tests; labs do not import or call one another.

**Tech Stack:** React 19 with Vite 7, JavaScript, FastAPI, Pydantic, Uvicorn, Pytest, Nginx, Docker Compose.

---

## Assumptions

- Python 3.12 and Node 22 are used in Docker images.
- Each lab is built from its own Dockerfile under `labs/<lab>`.
- Port 8080 is the only host port.
- External source access is not needed for the foundation health check.
- The repository is initialized before execution begins so commit steps can run.

## File Map

- `compose.yaml`: builds and wires all six services.
- `nginx/nginx.conf`: public launcher and path-prefix routing.
- `nginx/index.html`: static launcher.
- `labs/<lab>/Dockerfile`: independent multi-stage image.
- `labs/<lab>/frontend/`: React source for one lab.
- `labs/<lab>/backend/`: FastAPI source for one lab.
- `scripts/smoke-suite.sh`: public-route verification.

### Task 1: Define Every Lab's HTTP Contract

**Files:**
- Create: `labs/indexes/backend/app/schemas.py`
- Create: `labs/ai-architecture/backend/app/schemas.py`
- Create: `labs/cache/backend/app/schemas.py`
- Create: `labs/harness-signals/backend/app/schemas.py`
- Create: `labs/architecture-signals/backend/app/schemas.py`

- [ ] **Step 1: Write the identical public contract into each file**

```python
from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: Literal["ok"]
    lab: str


class DemoResponse(BaseModel):
    id: str
    title: str
    ready: Literal[True]
```

- [ ] **Step 2: Compile the contracts without importing the rest of each app**

Run:

```bash
python -m compileall labs/*/backend/app/schemas.py
```

Expected: all five files compile and no application implementation is required.

### Task 2: Write Failing Skeleton API Tests

**Files:**
- Create: `labs/indexes/backend/tests/test_api_contract.py`
- Create the equivalent file in each of the other four lab directories.

- [ ] **Step 1: Write this public-interface test in each lab, replacing the two constants**

```python
from fastapi.testclient import TestClient

from app.main import app


LAB_ID = "indexes"
LAB_TITLE = "Index Lab"
client = TestClient(app)


def test_health_contract():
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "lab": LAB_ID}


def test_demo_contract():
    response = client.get("/api/demo")

    assert response.status_code == 200
    assert response.json() == {
        "id": LAB_ID,
        "title": LAB_TITLE,
        "ready": True,
    }
```

Use `cache`, `ai-architecture`, `harness-signals`, and `architecture-signals` with their matching titles.

- [ ] **Step 2: Run each lab's test from its backend directory**

Run:

```bash
pytest -q
```

Expected: FAIL during import because `app.main` does not exist.

### Task 3: Implement the Skeleton APIs

**Files:**
- Create: `labs/<lab>/backend/app/__init__.py`
- Create: `labs/<lab>/backend/app/repository.py`
- Create: `labs/<lab>/backend/app/main.py`
- Create: `labs/<lab>/backend/requirements.txt`
- Create: `labs/<lab>/backend/requirements-dev.txt`

- [ ] **Step 1: Add the repository seam to each lab**

```python
from app.schemas import DemoResponse


class LessonRepository:
    def __init__(self, lab_id: str, title: str) -> None:
        self.lab_id = lab_id
        self.title = title

    def get_demo(self) -> DemoResponse:
        return DemoResponse(id=self.lab_id, title=self.title, ready=True)
```

- [ ] **Step 2: Add each FastAPI entrypoint, replacing the lab constants**

```python
from fastapi import FastAPI

from app.repository import LessonRepository
from app.schemas import DemoResponse, HealthResponse

LAB_ID = "indexes"
LAB_TITLE = "Index Lab"
app = FastAPI(title=LAB_TITLE)
lessons = LessonRepository(LAB_ID, LAB_TITLE)


@app.get("/api/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok", lab=LAB_ID)


@app.get("/api/demo", response_model=DemoResponse)
def demo() -> DemoResponse:
    return lessons.get_demo()
```

- [ ] **Step 3: Create the backend runtime and development dependency manifests**

Runtime `labs/<lab>/backend/requirements.txt`:
```text
fastapi==0.121.3
uvicorn[standard]==0.38.0
pydantic==2.14.4
```

Development `labs/<lab>/backend/requirements-dev.txt`:
```text
-r requirements.txt
httpx==0.28.1
pytest==8.4.2
```

- [ ] **Step 4: Run the lab tests**

Run from every lab backend:

```bash
pytest -q
```

Expected: `2 passed`.

### Task 4: Build the Five Skeleton Frontends

**Files:**
- Create: `labs/<lab>/frontend/package.json`
- Create: `labs/<lab>/frontend/index.html`
- Create: `labs/<lab>/frontend/src/main.jsx`
- Create: `labs/<lab>/frontend/src/App.jsx`
- Create: `labs/<lab>/frontend/vite.config.js`

- [ ] **Step 1: Add the same Vite manifest to each frontend**

```json
{
  "name": "technology-training-lab",
  "private": true,
  "type": "module",
  "scripts": {
    "dev": "vite",
    "build": "vite build",
    "preview": "vite preview"
  },
  "dependencies": {
    "@vitejs/plugin-react": "^5.1.1",
    "vite": "^7.2.2",
    "react": "^19.2.0",
    "react-dom": "^19.2.0"
  }
}
```

- [ ] **Step 2: Add the readiness UI, replacing title and path**

```jsx
import { useEffect, useState } from "react";

export default function App() {
  const [lesson, setLesson] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    fetch("./api/demo")
      .then((response) => {
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        return response.json();
      })
      .then(setLesson)
      .catch((cause) => setError(cause.message));
  }, []);

  if (error) return <main role="alert">Lab unavailable: {error}</main>;
  if (!lesson) return <main>Loading Index Lab…</main>;
  return <main><h1>{lesson.title}</h1><p>{lesson.id} lab ready</p></main>;
}
```

- [ ] **Step 3: Configure each lab's relative asset base**

```javascript
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  base: "./",
  plugins: [react()],
});
```

Relative assets are required because the same build is served from each Nginx path prefix.

- [ ] **Step 4: Build every frontend**

```bash
for lab in indexes ai-architecture cache harness-signals architecture-signals; do
  npm --prefix "labs/$lab/frontend" ci
  npm --prefix "labs/$lab/frontend" run build
done
```

Expected: each command emits a production build under `dist/`.

### Task 5: Package the Labs Independently

**Files:**
- Create: one `labs/<lab>/Dockerfile` per lab.
- Create: `labs/<lab>/.dockerignore`.

- [ ] **Step 1: Add this Dockerfile to every lab**

```dockerfile
FROM node:22-alpine AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app ./app
COPY --from=frontend /build/dist ./static
ENV PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

- [ ] **Step 2: Extend each API to serve its lab's SPA**

```python
from pathlib import Path

from fastapi.staticfiles import StaticFiles

static = Path(__file__).parents[1] / "static"
if static.exists():
    app.mount("/", StaticFiles(directory=static, html=True), name="static")
```

The mount must be declared after all `/api` routes.

### Task 6: Wire Nginx and Docker Compose

**Files:**
- Create: `compose.yaml`
- Create: `nginx/nginx.conf`
- Create: `nginx/index.html`

- [ ] **Step 1: Define one gateway and five independent services**

```yaml
services:
  gateway:
    image: nginx:1.28-alpine
    ports: ["8080:80"]
    volumes:
      - ./nginx/nginx.conf:/etc/nginx/nginx.conf:ro
      - ./nginx/index.html:/usr/share/nginx/html/index.html:ro
    depends_on:
      indexes: { condition: service_healthy }
      ai-architecture: { condition: service_healthy }
      cache: { condition: service_healthy }
      harness-signals: { condition: service_healthy }
      architecture-signals: { condition: service_healthy }

  indexes:
    build: ./labs/indexes
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/health')"]
      interval: 5s
      timeout: 2s
      retries: 10

  ai-architecture:
    build: ./labs/ai-architecture
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/health')"]
      interval: 5s
      timeout: 2s
      retries: 10

  cache:
    build: ./labs/cache
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/health')"]
      interval: 5s
      timeout: 2s
      retries: 10

  harness-signals:
    build: ./labs/harness-signals
    volumes:
      - harness_signals_data:/data
    environment:
      SIGNAL_DATABASE_PATH: /data/signals.db
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/health')"]
      interval: 5s
      timeout: 2s
      retries: 10

  architecture-signals:
    build: ./labs/architecture-signals
    volumes:
      - architecture_signals_data:/data
    environment:
      SIGNAL_DATABASE_PATH: /data/signals.db
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/health')"]
      interval: 5s
      timeout: 2s
      retries: 10

volumes:
  harness_signals_data:
  architecture_signals_data:
```

- [ ] **Step 2: Configure Nginx prefix routing**

```nginx
events {}
http {
  server {
    listen 80;
    root /usr/share/nginx/html;
    location / { try_files $uri /index.html; }
    location /indexes/ { proxy_pass http://indexes:8000/; }
    location /ai-architecture/ { proxy_pass http://ai-architecture:8000/; }
    location /cache/ { proxy_pass http://cache:8000/; }
    location /harness-signals/ { proxy_pass http://harness-signals:8000/; }
    location /architecture-signals/ { proxy_pass http://architecture-signals:8000/; }
  }
}
```

- [ ] **Step 3: Build the launcher**

```html
<!doctype html>
<html lang="en">
  <head><meta charset="utf-8"><title>Technology Training Labs</title></head>
  <body>
    <main>
      <h1>Technology Training Labs</h1>
      <nav aria-label="Training labs">
        <a href="/indexes/">Index Lab</a>
        <a href="/ai-architecture/">AI Architecture Faculty</a>
        <a href="/cache/">Cache Lab</a>
        <a href="/harness-signals/">Harness Engineering Signals</a>
        <a href="/architecture-signals/">AI &amp; Software Architecture Signals</a>
      </nav>
    </main>
  </body>
</html>
```

- [ ] **Step 4: Add the public smoke script**

```bash
#!/usr/bin/env sh
set -eu

base_url=${BASE_URL:-http://localhost:8080}
for route in indexes ai-architecture cache harness-signals architecture-signals; do
  curl --fail --silent --show-error "$base_url/$route/api/health" >/dev/null
  curl --fail --silent --show-error "$base_url/$route/" | grep -q "<div id=\"root\">"
done
```

- [ ] **Step 5: Start and verify the skeleton**

```bash
docker compose up --build -d
curl --fail http://localhost:8080/indexes/api/health
curl --fail http://localhost:8080/ai-architecture/api/health
curl --fail http://localhost:8080/cache/api/health
curl --fail http://localhost:8080/harness-signals/api/health
curl --fail http://localhost:8080/architecture-signals/api/health
chmod +x scripts/smoke-suite.sh
scripts/smoke-suite.sh
```

Expected: five JSON responses with `"status":"ok"`.

- [ ] **Step 6: Commit**

```bash
git add compose.yaml nginx labs
git commit -m "feat: add training labs walking skeleton"
```

