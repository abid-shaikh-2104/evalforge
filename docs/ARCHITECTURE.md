# Architecture

> Status: M8. The application, worker, queue adapters, and public read-only demo are
> implemented. Hosted deployment assets exist; a live URL requires provider accounts.

## Shape

EvalForge is a **modular monolith**: one FastAPI application organised by domain module,
plus a separately executable worker process that shares the same code. It intentionally
avoids microservices.

```text
                     ┌──────────────────────┐
                     │     React Frontend   │
                     │   TypeScript + Vite  │
                     └──────────┬───────────┘
                                │ HTTPS / REST
                                ▼
                     ┌──────────────────────┐
                     │      FastAPI         │
                     │    Modular Backend   │
                     └──────────┬───────────┘
                                │
              ┌─────────────────┼─────────────────┐
              ▼                 ▼                 ▼
       ┌────────────┐    ┌─────────────┐   ┌──────────────┐
       │ PostgreSQL │    │ Object      │   │ AI Provider  │
       │ + pgvector │    │ Storage     │   │ Abstraction  │
       └────────────┘    └─────────────┘   └──────────────┘
              │
              ▼
       ┌──────────────┐        ┌──────────────┐
       │ Job Queue    │───────▶│ Background   │
       │ PostgreSQL   │        │ Worker       │
       └──────────────┘        └──────────────┘
```

## Implemented capabilities

- FastAPI app factory (`backend/app/main.py`) with a versioned router under `/api/v1`.
- Typed, validated configuration via `pydantic-settings` that fails fast on missing or
  invalid values (`backend/app/core/config.py`).
- Health endpoint that checks database connectivity and pgvector availability
  (`backend/app/api/v1/health.py`).
- SQLAlchemy engine management (`backend/app/db/session.py`).
- Identity and tenancy models with Alembic migrations (`backend/app/models`,
  `backend/migrations`).
- Argon2 password hashing and JWT bearer access tokens (`backend/app/core/security.py`).
- Auth, workspace, and project routers delegating to an ownership-enforcing service layer
  (`backend/app/services/identity.py`).
- Frontend auth session, login/register pages, and a protected project dashboard.
- Document ingestion: S3-compatible storage, PDF/TXT validation and extraction, text
  cleaning, chunking, and document/chunk persistence (`backend/app/services/documents.py`).
- PostgreSQL-backed job queue with idempotency keys, bounded retries, and error recording
  (`backend/app/jobs`).
- Worker loop that polls the queue and processes ingestion jobs (`backend/app/worker.py`).
- Deterministic hashing embeddings computed during ingestion and stored in a
  `vector(256)` column with an HNSW cosine index (`backend/app/providers/embeddings.py`).
- Retrieval-augmented query endpoint: embed the question, rank chunks with pgvector,
  build a grounded prompt, and generate an answer with a provider abstraction
  (`backend/app/retrieval`, `backend/app/services/query.py`).
- Mock (credential-free, deterministic) and Groq (hosted, OpenAI-compatible) LLM providers
  (`backend/app/providers/llm.py`).
- Dataset management: CRUD, reusable examples, and reporting CSV import with header,
  row-level, duplicate, and size/row-limit validation (`backend/app/services/datasets.py`).
- Evaluation metric library: custom heuristic context precision/recall and faithfulness,
  embedding-cosine answer similarity/relevancy, and an optional LLM-as-a-judge path with
  recorded metric versions, evaluator model, and prompt version (`backend/app/evaluation`).
- Frontend document upload, status display, chunk inspection, deletion, a grounded
  question/answer panel with retrieved sources, and a dataset manager with CSV import
  results and an example editor.
- Docker Compose topology: PostgreSQL + pgvector, Redis, LocalStack, API, worker, and
  the frontend dev server.
- React + TypeScript + Tailwind frontend shell with routing and server-state management.

## Document ingestion pipeline

```text
Upload (multipart)
  → validate extension, size, magic bytes / encoding
  → store original object (S3 or LocalStack)
  → create document row (pending)
  → enqueue idempotent process_document job
  → worker: mark processing, fetch object, extract text
  → clean text, chunk with size/overlap
  → embed every chunk (deterministic hashing provider)
  → replace chunks + embeddings in one transaction, mark indexed
```

Failures are recorded on both the document (`status=failed`, `error`) and the job
(`error`, attempt count). Retries use bounded exponential backoff by attempt.

## Retrieval and generation pipeline

```text
Question
  → embed with the configured EmbeddingProvider (hash, 256 dims)
  → pgvector cosine-distance top-k over owned, indexed chunks
  → build a numbered-context prompt with a grounding system message
  → generate with the configured LLMProvider (mock default, or Groq)
  → return answer + retrieved chunks, scores, provider/model, timings
```

- The embedding provider is an abstraction; the hashing implementation is deterministic,
  CPU-only, and works without credentials. Hosted embeddings can be added behind the same
  interface, but changing dimensionality requires a schema migration.
- The LLM provider is an abstraction with a deterministic mock and a Groq
  (OpenAI-compatible) adapter. Provider keys come only from environment variables.
- Provider/network failures raise a sanitised `502`; raw responses and secrets are not
  returned to clients or logged.
- Query traces and persisted query metadata remain deferred to M6.

## Dataset and evaluation pipeline

```text
Dataset create
  → examples via API or CSV import
  → import validates header, required columns, row fields, metadata JSON
  → duplicates skipped; invalid rows reported with line numbers
  → examples stored for reuse across experiments

Evaluation (implemented)
  → context precision / recall (custom token-overlap heuristics)
  → answer similarity / relevancy (embedding cosine)
  → faithfulness (token-support heuristic or optional LLM judge)
  → each result records method, metric version, evaluator model, prompt version

Experiment runner (M5)
  → create experiment with immutable JSONB configuration snapshot
  → enqueue run_experiment with idempotency key experiment:<id>
  → worker snapshots each example, runs RAG + evaluation
  → persists per-example results, timings, chunks, metrics, sanitised errors
  → aggregates successful scores (mean/min/max/count) and final status
  → duplicate delivery is idempotent; unexpected job errors use bounded retry/backoff
```

- Metrics are documented **custom approximations**, not canonical RAGAS metrics.
- The LLM judge is optional and disabled by default. Judge failures fall back to the
  heuristic and are recorded rather than crashing evaluation.
- Per-example provider failures are persisted and do not abort sibling examples; the
  experiment finishes `failed` if any example failed. Job-level retries restart and replace
  the experiment's result rows.
- Traces are persisted for queries and experiment examples (`traces`, `trace_events`) and
  power the trace explorer and execution timeline.

## Job queue design

- `JobQueue` abstraction (`backend/app/jobs/base.py`) with two adapters:
  - PostgreSQL adapter (default): `SELECT … FOR UPDATE SKIP LOCKED` for safe concurrent
    claiming (`backend/app/jobs/database.py`).
  - SQS adapter: publishes a notification containing the job id to SQS/LocalStack while
    PostgreSQL remains the source of truth (`backend/app/jobs/sqs.py`).
- The worker (`backend/app/jobs/runner.py`) resolves the adapter through
  `get_job_queue()` and runs the same handler registry for both backends.
- The SQS worker receives a notification and claims the referenced database row. If a
  message is missing, malformed, early, or lost, it falls back to database polling, so a
  publish failure cannot strand a committed job.
- Unique `idempotency_key` prevents duplicate enqueue for the same document or experiment.
- Handlers are idempotent: an already-indexed document is not reprocessed, chunks are
  replaced rather than appended, and an already-succeeded experiment is not recomputed.
- Experiment execution replaces prior result rows for the same experiment, with a unique
  `(experiment_id, position)` constraint.
- Retries use bounded attempts and linear backoff. When attempts are exhausted the job is
  marked `failed` (the dead-letter state) with sanitised error text; the SQS adapter also
  publishes the exhausted job to `<queue>-dlq`.
- Delivery is at-least-once; exactly-once is not claimed.

## Planned modules

| Module | Milestone |
|---|---|
| Users, workspaces, projects, auth | M1 — implemented |
| Document ingestion + background jobs | M2 — implemented |
| Embeddings, pgvector retrieval, RAG query | M3 — implemented |
| Datasets, CSV import, evaluation metrics | M4 — implemented |
| Experiment runner + immutable snapshots | M5 — implemented |
| Dashboard, comparison, trace explorer | M6 — implemented |
| SQS queue adapter, hardening | M7 — implemented |
| Hosted deployment + public demo | M8 — implemented |

## Public demo mode

The public demo reuses the normal read-only API rather than a separate mock server:

```text
Landing page
  → GET /api/v1/demo                     (is it enabled and seeded?)
  → POST /api/v1/demo/session            (rate-limited, short-lived JWT)
  → GET  /api/v1/workspaces, projects, documents, datasets,
         experiments, comparisons, traces
  → any non-GET request                  403 read-only
```

- The seeded user has `is_demo=true` and a random password hash.
- `get_current_user` blocks non-GET/HEAD/OPTIONS for that user, so future mutating routes
  are protected by default.
- The frontend hides or disables mutation controls and shows a sample-data banner, but the
  API is the authority.
- Registration can be closed with `ALLOW_REGISTRATION=false`.
- The read-only demo needs no worker, bucket, or AI key: seed data is written directly and
  served through existing read endpoints using deterministic hash/mock providers.

## Hosted topology

```text
Cloudflare Pages (static React)
        │  HTTPS + CORS
        ▼
Render free web service (FastAPI/Docker)
        │
        ├── Supabase PostgreSQL + pgvector
        └── optional S3-compatible bucket (writable mode only)
```

A Mermaid version of this diagram is in the [README](../README.md#architecture).

## Request lifecycle

1. Request enters FastAPI; routed to a versioned endpoint.
2. Middleware assigns a request id, emits it in logs/response headers, and applies security
   headers.
3. Authentication resolves the user from the JWT bearer token (M1).
4. Authorisation checks ownership at the repository/service layer, not just the frontend.
5. Rate limiting protects authentication and cost-bearing endpoints.
6. Service layer performs work via repositories and providers.
7. Domain events requiring async work enqueue a job.
8. A worker claims the job, processes it idempotently, and records status.

## Worker design

- Database-backed queue is the default deployment strategy; `QUEUE_BACKEND=sqs` switches
  the notification layer without changing handlers.
- SQS (LocalStack locally) is a notification channel only; the database row controls
  claiming, retries, and terminal state.
- Delivery is **at-least-once**; handlers must be idempotent. Exactly-once is not claimed.
- Queue failures and exhausted retries are documented in
  [FAILURE_MODES.md](FAILURE_MODES.md).
