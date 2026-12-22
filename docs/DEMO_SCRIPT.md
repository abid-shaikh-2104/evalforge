# Demo Script

A 4–6 minute walkthrough for interviews. The public demo is read-only; use a local writable
account when recording uploads or experiment launches.

> **Recorded walkthrough:** [evalforge-demo.mp4](demo/evalforge-demo.mp4) — a captioned,
> silent screencast of the hosted read-only demo (landing → documents → datasets →
> experiments → comparison → traces). The script below is the longer interview version and
> covers the local writable flow.

## Before recording

1. Deploy or start the app and confirm:
   ```bash
   curl -sS http://localhost:8000/api/v1/health
   curl -sS http://localhost:8000/api/v1/demo
   ```
2. Seed the demo if needed:
   ```bash
   cd backend
   python -m app.seed_demo          # or --reset
   ```
3. Open the frontend, clear localStorage if a stale token causes a redirect loop, and keep
   the browser at a readable zoom (125–150%).
4. Have the README architecture diagram and `docs/FAILURE_MODES.md` open in another tab in
   case a question goes deeper.

## Script

### 0:00 — Problem and scope

> "EvalForge is evaluation and observability infrastructure for RAG applications. Instead of
> another chatbot, it handles the workflow around an AI feature: ingest documents, build
> evaluation datasets, run repeatable experiments, compare metric deltas, and inspect every
> trace."

Call out the stack: React/TypeScript frontend, FastAPI/SQLAlchemy/PostgreSQL + pgvector
backend, background worker, and provider abstractions with deterministic mock defaults.

### 0:40 — Public demo entry

1. Open the landing page.
2. Point out **Explore the demo** and the "no account or API key" copy.
3. Click it. Show the amber **Sample data** badge and read-only banner.
4. In the workspaces panel, point out the disabled create form; explain that the API also
   returns `403` for any non-GET request from the demo account.

> "The demo is not a separate fake app. It uses a normal short-lived token for a seeded user;
> the shared auth dependency blocks writes server-side."

### 1:20 — Seeded project and documents

1. Open the seeded **Support Copilot** project via **Documents**.
2. Show the three indexed documents and their chunk counts.
3. Expand one document and show chunks.
4. Optionally show the upload control is disabled.

> "The seed writes real document/chunk rows and deterministic hash embeddings. No bucket or
> worker is required for the read-only demo."

### 2:00 — Query traces (read-only) or live query (local)

- **Public demo:** scroll to **Execution traces**, filter by `query`, open a trace, and show
  retrieval and generation events, latency, and retrieved chunks.
  > "Queries are disabled for anonymous visitors because they are POST requests and call a
  > provider. The seeded traces show the same pipeline output without spending tokens."
- **Local writable recording:** use **Ask the project** with
  "How long do customers have to request a refund?" and show the grounded answer plus
  sources and similarity scores. Then open the new trace.

### 2:50 — Datasets and experiments

1. Open **Datasets**. Show one dataset with four examples and expected answers.
2. Open **Experiments**. Show the two completed runs (top-2 vs top-4 retrieval).
3. Open one experiment and show:
   - aggregate metric means, min/max/count;
   - per-example answers, expected answers, metric scores, retrieved chunks;
   - execution timeline and succeeded/failed counts.
4. Open **Compare experiments**, choose the two runs, and show metric deltas.

> "Metrics are documented custom heuristics, not RAGAS. The snapshot records providers and
> settings so a run is reproducible."

### 4:00 — Reliability and security

1. Show the health badge / `/health` response (`database: reachable`, `pgvector: true`).
2. Briefly show `render.yaml`, `_redirects`, and the deployment docs.
3. Mention:
   - PostgreSQL is the queue source of truth; SQS is a notification adapter with DB
     fallback and a dead-letter publication on exhausted retries;
   - bounded retries, idempotency keys, idempotent handlers, at-least-once delivery;
   - per-IP auth limiting and per-user expensive-operation limiting;
   - request IDs and security headers;
   - ownership checks at the service layer (foreign resources return `404`).

### 5:00 — Close

> "The project is designed to run with no paid services and no external AI key. The public
> demo is deliberately read-only so visitors cannot enqueue expensive work. The trade-offs
> and next steps are in the interview notes."

## Recovery lines

- **Demo button disabled:** `/api/v1/demo` says `seeded=false`. Run the seed or set
  `SEED_DEMO_ON_STARTUP=true`.
- **Cold start / first request slow:** explain the free-tier sleep, reload once, and keep
  talking through the architecture.
- **Provider failure:** the mock provider means the demo should not depend on Groq; if it is
  configured and failing, switch back to `LLM_PROVIDER=mock`.
- **No live URL during the interview:** run Docker Compose locally and screen-share; the
  README and architecture diagram remain accurate.

## What not to claim

- Do not call the metrics RAGAS or state benchmark numbers as general RAG quality.
- Do not claim exactly-once processing.
- Do not claim production-grade security or unlimited free hosting.
- Do not claim hosted deployment or a recorded video exists until it does.
