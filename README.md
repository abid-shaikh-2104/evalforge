# EvalForge

[![CI](https://github.com/abid-shaikh-2104/evalforge/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/abid-shaikh-2104/evalforge/actions/workflows/ci.yml)

**Evaluation and observability for RAG applications.**

EvalForge is a developer platform for building, evaluating, comparing, and debugging
retrieval-augmented generation systems. It ingests knowledge documents, runs RAG queries,
executes repeatable evaluation experiments, and exposes traces for inspection.

> Status: **M8 — Deployment and Portfolio** — implemented and deployed.
>
> **Live demo:** [https://evalforge.pages.dev](https://evalforge.pages.dev) — explore seeded
> sample data in read-only mode; no account or API key is required. The API runs on Render's
> free tier and sleeps when idle, so the first request may take 30–60 seconds to wake.
>
> **Demo video:** [watch the 1:48 walkthrough](docs/demo/evalforge-demo.mp4) — a captioned,
> silent screencast of the hosted demo. See
> [docs/IMPLEMENTATION_STATUS.md](docs/IMPLEMENTATION_STATUS.md) and the
> [deployment guide](docs/DEPLOYMENT.md).

## Screenshots

[![Watch the EvalForge demo walkthrough](docs/screenshots/demo-poster.png)](docs/demo/evalforge-demo.mp4)

*Captioned, silent walkthrough of the live read-only demo: landing → documents → datasets →
experiments → comparison → traces.*

| Grounded query with retrieved sources | Experiment metrics and per-example results |
|---|---|
| ![Query panel](docs/screenshots/query.png) | ![Experiment results](docs/screenshots/experiments.png) |
| **Experiment comparison — metric deltas and config diff** | **Execution traces — retrieval and generation timeline** |
| ![Experiment comparison](docs/screenshots/comparison.png) | ![Execution traces](docs/screenshots/traces.png) |
| **Public read-only demo landing** | **Seeded demo dashboard (sample data)** |
| ![Landing page](docs/screenshots/landing.png) | ![Demo dashboard](docs/screenshots/demo-dashboard.png) |

## Stack

| Layer | Technology |
|---|---|
| Frontend | React, TypeScript, Vite, Tailwind CSS, React Router, TanStack Query, Recharts |
| Backend | Python 3.12, FastAPI, Pydantic, SQLAlchemy, Alembic, Pytest, HTTPX |
| Data | PostgreSQL + pgvector, Redis, LocalStack 3.8.1 (S3/SQS) |
| Tooling | uv, Ruff, Docker Compose, GitHub Actions |

## Architecture

```mermaid
flowchart TD
    Browser[React SPA<br/>Cloudflare Pages] -->|REST / HTTPS| API[FastAPI API<br/>Render free web service]
    API -->|SQL| DB[(PostgreSQL + pgvector<br/>Supabase free tier)]
    API -->|optional| Store[(S3-compatible storage)]
    API -->|enqueue / read| Jobs[(jobs table)]
    Worker[Worker process<br/>optional for writable mode] -->|claim / retry / ack| Jobs
    Worker -->|SQL| DB
    Worker -->|read / write| Store
    API -->|optional| LLM[LLM provider<br/>mock by default, Groq optional]
    Worker -->|optional| LLM

    Demo[Public demo visitor] -.->|short-lived token| API
    API -.->|GET only; non-GET blocked| Demo
```

The demo path is a normal authenticated read path with a server-side write block, not a
separate fake backend. A worker is not required for the hosted demo because its data is
seeded ahead of time. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and
[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Repository layout

```text
backend/        FastAPI application, tests, Dockerfile
frontend/       Vite React-TS application
infrastructure/ Docker init scripts and shared container assets
docs/           Architecture, API, data model, evaluation, deployment, security
scripts/        Developer utility scripts
docker-compose.yml
render.yaml     Free-tier Render blueprint for the API
```

## Prerequisites

- Docker Engine + Docker Compose v2
- Node.js 24+ and npm 11+ (only for frontend work outside Docker)

> The backend is pinned to Python 3.12 inside Docker. Do not rely on the host Python
> version to run the backend.

## Local setup

1. Create your environment file:

   ```bash
   cp .env.example .env
   ```

   The defaults are sufficient for local Docker Compose runs.

2. Start the full stack:

   ```bash
   docker compose up -d --build
   ```

3. Verify:

   ```bash
   curl http://localhost:8000/api/v1/health
   ```

   A healthy response returns HTTP 200 with `"status": "ok"` and
   `"checks": {"database": "reachable", "pgvector": true}`.

4. Open the app:

   - Frontend: http://localhost:5173
   - API docs: http://localhost:8000/docs

   Create an account at http://localhost:5173/register, then use the dashboard to create
   workspaces and projects. Open a project's documents to upload PDF/TXT files; the
   worker extracts text, chunks it, and stores embeddings asynchronously. Use the "Ask the
   project" panel to run a retrieval-grounded query and inspect the source chunks. Create
   datasets and import evaluation examples from CSV or the example editor, then launch an
   experiment against a dataset and inspect aggregate and per-example results.

6. Seed the public demo (optional, idempotent):

   ```bash
   docker compose run --rm api python -m app.seed_demo
   # Recreate from scratch:
   docker compose run --rm api python -m app.seed_demo --reset
   ```

   Open http://localhost:5173 and choose **Explore the demo**. The seed creates a
   fictional support workspace with three indexed documents, a four-example dataset, two
   completed experiments, and query traces. The results are deterministic outputs of the
   local hash/mock providers, not fabricated benchmarks.

7. Stop:

   ```bash
   docker compose down          # keep data
   docker compose down -v       # also remove volumes
   ```

### Services and ports

| Service | URL / port |
|---|---|
| Frontend (Vite) | http://localhost:5173 |
| API (FastAPI) | http://localhost:8000 |
| PostgreSQL | localhost:5432 |
| Redis | localhost:6379 |
| LocalStack | http://localhost:4566 |

### Public read-only demo

Set these on a hosted deployment to expose sample data without allowing mutations:

```dotenv
DEMO_ENABLED=true
DEMO_EMAIL=demo@example.com
DEMO_TOKEN_EXPIRE_MINUTES=60
ALLOW_REGISTRATION=false
SEED_DEMO_ON_STARTUP=true
LLM_PROVIDER=mock
EMBEDDING_PROVIDER=hash
```

`GET /api/v1/demo` reports availability; `POST /api/v1/demo/session` issues a short-lived
token for the seeded account. The API rejects every non-GET request for that account, so
the demo cannot upload, enqueue experiments, or call providers. No worker, bucket, or AI
key is required.

Deployment steps for Supabase, Render, and Cloudflare Pages are in
[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md). `render.yaml` and
`frontend/public/_redirects` are ready to use; nothing is deployed automatically.

## Backend tests and linting

Run inside the API container:

```bash
docker compose run --rm api uv run pytest
docker compose run --rm api uv run ruff check .
docker compose run --rm api uv run ruff format --check .
```

If `uv` and Python 3.12 are available locally, the same commands work from `backend/`:

```bash
cd backend
uv sync
uv run pytest
uv run ruff check .
```

## Frontend

```bash
cd frontend
npm install
npm run dev      # http://localhost:5173
npm run build
npm run lint
```

## Environment variables

All variables are documented in [.env.example](.env.example). Key settings:

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL connection URL (psycopg driver). Required. |
| `REDIS_URL` | Redis connection URL. |
| `S3_ENDPOINT_URL` | S3-compatible endpoint (LocalStack locally). |
| `S3_BUCKET` | Object storage bucket name. |
| `EMBEDDING_PROVIDER` | Embedding backend (`hash`, deterministic, no credentials). |
| `RETRIEVAL_TOP_K` | Default number of chunks retrieved per query. |
| `LLM_PROVIDER` | Answer provider: `mock` (default) or `groq`. |
| `GROQ_API_KEY` | Required only when `LLM_PROVIDER=groq`. |
| `GROQ_MODEL` | Groq model id (default `llama-3.1-8b-instant`). |
| `MAX_DATASET_IMPORT_ROWS` | Maximum CSV rows accepted per dataset import. |
| `ENABLE_LLM_JUDGE` | Enable the optional LLM judge for faithfulness/relevancy. |
| `QUEUE_BACKEND` | `database` (default) or `sqs` notification adapter. |
| `SQS_QUEUE_NAME` | SQS job queue name (default `evalforge-jobs`). |
| `SQS_ENDPOINT_URL` | SQS endpoint (LocalStack locally). |
| `RATE_LIMIT_ENABLED` | Enable in-process rate limiting (default `true`). |
| `RATE_LIMIT_AUTH_PER_WINDOW` | Auth attempts per client IP per window. |
| `RATE_LIMIT_EXPENSIVE_PER_WINDOW` | Cost-bearing requests per user per window. |
| `DEMO_ENABLED` | Expose the public read-only demo (default `true`). |
| `DEMO_EMAIL` | Seeded demo account email (must be unique). |
| `DEMO_TOKEN_EXPIRE_MINUTES` | Lifetime of demo tokens (default `60`). |
| `ALLOW_REGISTRATION` | Set `false` to close public account creation. |
| `SEED_DEMO_ON_STARTUP` | Idempotently seed the demo when the API starts. |
| `CORS_ORIGINS` | Comma-separated allowed frontend origins. |
| `VITE_API_BASE_URL` | Frontend API base path. |
| `VITE_PROXY_TARGET` | Vite dev proxy target for `/api`. |

## Known limitations (M8)

- Evaluation metrics are documented custom approximations, not canonical RAGAS metrics.
  Answer similarity/relevancy use lexical hashing embeddings, and the optional LLM judge is
  not ground truth.
- Embeddings are deterministic hashing vectors that capture lexical overlap, not deep
  semantics; hosted embedding providers are not wired up yet. The vector column is fixed at
  256 dimensions.
- The default LLM provider is a deterministic mock. Hosted answers require
  `LLM_PROVIDER=groq` and a `GROQ_API_KEY`; free-tier availability is subject to change.
- Access tokens are stored in the browser's `localStorage`; there is no refresh-token or
  revocation flow yet.
- Document and experiment processing are at-least-once with bounded retries; exactly-once
  is not claimed. Experiment result writes are idempotent per position.
- Only PDF and TXT uploads are supported; text extraction quality depends on the source
  PDF.
- Docker Compose is a development topology, not a production deployment. The API runs
  `alembic upgrade head` on startup, and the worker processes the database queue or SQS
  notifications depending on `QUEUE_BACKEND`.
- Rate limiting is in-process; a multi-replica deployment needs a shared limiter.
- Stale `running` jobs after a hard worker crash require manual requeue.
- No trace retention/cleanup policy yet; trace rows accumulate.
- LocalStack is pinned to `3.8.1`; newer `latest` images require a paid auth token.
- No secrets are provided; do not commit `.env`.
- The public demo is read-only by design. A hosted writable deployment needs a worker and
  object storage, and Render's free tier does not include background workers.
- Hosted free tiers can sleep, pause, or expire. The live demo runs on Render (sleeps after
  15 minutes idle), Supabase (pauses after ~7 days of low activity), and Cloudflare Pages.
  A scheduled GitHub Actions workflow (`.github/workflows/keepalive.yml`) pings the API
  health endpoint every 10 minutes to keep Render warm and Supabase active; GitHub disables
  scheduled workflows after 60 days without repository activity.
- Demo metrics are the project's documented custom heuristics over deterministic mock/hash
  providers; they are not RAGAS scores and should not be presented as benchmarks.

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [API](docs/API.md)
- [Data model](docs/DATA_MODEL.md)
- [Evaluation](docs/EVALUATION.md)
- [Deployment](docs/DEPLOYMENT.md)
- [Failure modes](docs/FAILURE_MODES.md)
- [Security](docs/SECURITY.md)
- [Demo script](docs/DEMO_SCRIPT.md)
- [Demo video](docs/demo/evalforge-demo.mp4)
- [Interview notes](docs/INTERVIEW_NOTES.md)
- [Resume bullets](docs/RESUME_BULLETS.md)
- [Implementation status](docs/IMPLEMENTATION_STATUS.md)
- [Project blueprint](docs/PROJECT_BLUEPRINT.md)

## License

[MIT](LICENSE) © 2026 Abid Shaikh
