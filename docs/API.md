# API

Base path: `/api/v1`. Interactive docs are served at `/docs` (OpenAPI at `/openapi.json`).

> Status: **M8**. Health, authentication, workspaces, projects, document ingestion,
> retrieval-augmented query, datasets, CSV import, evaluation metrics, experiments,
> comparison, traces, dashboard statistics, and the public read-only demo are implemented.
> Hosted deployment assets are included; a live URL requires provider accounts.

## Conventions

- UUID identifiers.
- JSON request/response bodies with explicit Pydantic schemas.
- Errors use `{"detail": "message"}` with `401`, `404`, `409`, `413`, `422`, `429`, or `502`
  as appropriate.
- Authenticated routes require `Authorization: Bearer <token>`.
- Authentication and cost-bearing routes are rate limited; `429` responses include a
  `Retry-After` header.
- Responses include `X-Request-ID` and conservative security headers.

## Health

### `GET /api/v1/health`

Reports application and dependency health.

**200 OK** when the database is reachable and pgvector is installed:

```json
{
  "status": "ok",
  "app": "EvalForge",
  "environment": "local",
  "version": "0.1.0",
  "checks": { "database": "reachable", "pgvector": true }
}
```

A reachable database without pgvector returns `503` with `"status": "degraded"`. An
unreachable database returns `503` with sanitised details.

## Authentication

### `POST /api/v1/auth/register`

```json
{ "email": "dev@example.com", "password": "password123", "full_name": "Dev" }
```

**201 Created** with the user (no password fields). Duplicate email → `409`.
Returns `403` when `ALLOW_REGISTRATION=false`.

### `POST /api/v1/auth/login`

```json
{ "email": "dev@example.com", "password": "password123" }
```

**200 OK**:

```json
{ "access_token": "<jwt>", "token_type": "bearer" }
```

Invalid credentials → `401`.

### `GET /api/v1/auth/me`

Requires a bearer token. **200 OK** with the current user:

```json
{
  "id": "…",
  "email": "dev@example.com",
  "full_name": "Dev",
  "is_active": true,
  "is_demo": false,
  "created_at": "2026-12-10T00:00:00Z"
}
```

## Public demo

These routes are unauthenticated. `POST /api/v1/demo/session` is rate-limited per client
IP and returns a short-lived token for the seeded demo user.

### `GET /api/v1/demo`

```json
{
  "enabled": true,
  "seeded": true,
  "read_only": true,
  "demo_email": "demo@example.com",
  "message": "Explore seeded sample data in read-only mode; no account or API key is required."
}
```

`seeded=false` means the seed has not run; `POST /demo/session` then returns `503`.

### `POST /api/v1/demo/session`

```json
{
  "access_token": "<jwt>",
  "token_type": "bearer",
  "expires_in": 3600,
  "demo": true,
  "read_only": true
}
```

The demo user may call `GET`/`HEAD`/`OPTIONS` routes owned by the seeded account. Any
non-GET request returns `403` with `"The public demo is read-only…"`. Disabled demo → `404`.

## Workspaces

All routes require authentication and are scoped to the current user.

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/v1/workspaces` | List the user's workspaces |
| `POST` | `/api/v1/workspaces` | Create a workspace (`{"name": "…"}`) |
| `GET` | `/api/v1/workspaces/{workspace_id}` | Read one workspace |
| `PATCH` | `/api/v1/workspaces/{workspace_id}` | Rename a workspace |
| `DELETE` | `/api/v1/workspaces/{workspace_id}` | Delete a workspace and its projects |

Creating returns `201`; deleting returns `204`. A workspace owned by another user is
reported as `404`.

## Projects

All routes require authentication and are scoped through workspace ownership.

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/v1/projects` | List projects, optional `?workspace_id=` |
| `POST` | `/api/v1/projects` | Create a project |
| `GET` | `/api/v1/projects/{project_id}` | Read one project |
| `PATCH` | `/api/v1/projects/{project_id}` | Update name/description |
| `DELETE` | `/api/v1/projects/{project_id}` | Delete a project |

Create body:

```json
{ "workspace_id": "…", "name": "RAG eval", "description": "Optional" }
```

Creating returns `201`; deleting returns `204`. A project owned by another user, or a
create attempt against someone else's workspace, is reported as `404`.

## Documents

All routes require authentication and resolve ownership through project → workspace.

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/v1/projects/{project_id}/documents` | Upload a PDF or TXT (`multipart/form-data`, field `file`) |
| `GET` | `/api/v1/projects/{project_id}/documents` | List documents in a project |
| `GET` | `/api/v1/documents/{document_id}` | Read a document and its processing status |
| `GET` | `/api/v1/documents/{document_id}/chunks` | List the document's chunks |
| `DELETE` | `/api/v1/documents/{document_id}` | Delete the document and its chunks |

Upload returns `201` with the document in `pending` status and enqueues a background
ingestion job. The worker moves the status to `processing` and then `indexed` (or
`failed`, with `error` populated). Invalid types, empty files, malformed PDFs, and
non-UTF-8 text return `422`; uploads over the size limit return `413`.

Document response:

```json
{
  "id": "…",
  "project_id": "…",
  "filename": "notes.txt",
  "content_type": "text/plain",
  "size_bytes": 1234,
  "status": "indexed",
  "error": null,
  "chunk_count": 4,
  "created_at": "2026-12-10T00:00:00Z",
  "updated_at": "2026-12-10T00:00:05Z"
}
```

Chunk response entries include `chunk_index`, `content`, and `char_count`. The worker also
computes and stores a 256-dimension embedding for every chunk, used by the query endpoint.

## Query

### `POST /api/v1/projects/{project_id}/query`

Retrieval-augmented generation scoped to one project. Requires authentication; a project
owned by another user is reported as `404`.

```json
{ "question": "How does cosine similarity rank chunks?", "top_k": 5 }
```

`question` is required (1–2000 characters, surrounding whitespace removed). `top_k` is
optional (1–20); when omitted the server default (`RETRIEVAL_TOP_K`) is used.

The endpoint embeds the question, ranks the project's indexed chunks by cosine similarity,
builds a grounded prompt, and calls the configured LLM provider (`mock` by default, or
`groq`). **200 OK** returns the answer plus the retrieved sources:

```json
{
  "question": "How does cosine similarity rank chunks?",
  "answer": "Based on the retrieved context: …",
  "provider": "mock",
  "model": "deterministic-mock-v1",
  "usage": null,
  "retrieval_ms": 1.2,
  "generation_ms": 0.1,
  "latency_ms": 1.3,
  "chunks": [
    {
      "chunk_id": "…",
      "document_id": "…",
      "filename": "retrieval.txt",
      "chunk_index": 0,
      "content": "Vector search uses cosine similarity …",
      "score": 0.71
    }
  ],
  "trace_id": "…"
}
```

`score` is cosine similarity (higher is better) and chunks are returned in descending score
order. Chunks are only included when the document is `indexed` and has an embedding. An
upstream provider failure returns `502` with a sanitised detail.

## Datasets

Dataset routes require authentication and resolve ownership through
dataset → project → workspace; foreign resources return `404`.

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/v1/projects/{project_id}/datasets` | List datasets with example counts |
| `POST` | `/api/v1/projects/{project_id}/datasets` | Create a dataset |
| `GET` | `/api/v1/datasets/{dataset_id}` | Read a dataset |
| `PATCH` | `/api/v1/datasets/{dataset_id}` | Rename or re-describe a dataset |
| `DELETE` | `/api/v1/datasets/{dataset_id}` | Delete a dataset and its examples (blocked with `409` when experiments reference it) |
| `GET` | `/api/v1/datasets/{dataset_id}/examples` | List examples |
| `POST` | `/api/v1/datasets/{dataset_id}/examples` | Create an example |
| `POST` | `/api/v1/datasets/{dataset_id}/import` | Import examples from CSV (`multipart/form-data`, field `file`) |
| `PATCH` | `/api/v1/dataset-examples/{example_id}` | Update an example |
| `DELETE` | `/api/v1/dataset-examples/{example_id}` | Delete an example |

Create body:

```json
{ "name": "RAG QA", "description": "Evaluation questions" }
```

Dataset names are unique per project (case-insensitive); duplicates return `409`.
A dataset response includes `example_count`.

Example create body:

```json
{
  "question": "What does cosine similarity compare?",
  "expected_answer": "The angle between two vectors.",
  "reference_context": "Optional supporting text",
  "metadata": { "difficulty": "easy" }
}
```

`question` and `expected_answer` are required and non-blank. `reference_context` and
`metadata` (a JSON object) are optional.

### CSV import

The file must be UTF-8 CSV with a header row containing at least `question` and
`expected_answer`. Optional columns are `reference_context` and `metadata` (a JSON object
per row). Header names are trimmed and case-insensitive; duplicate or missing required
headers return `422`.

Valid rows are inserted. Invalid rows are reported with line numbers, duplicates (within
the file or already in the dataset, compared case-insensitively after whitespace
normalisation) are skipped, and the response reports counts:

```json
{
  "total_rows": 12,
  "imported": 9,
  "skipped_duplicates": 1,
  "invalid_row_count": 2,
  "invalid_rows": [
    { "row": 4, "error": "expected_answer is required" },
    { "row": 9, "error": "metadata must be valid JSON" }
  ]
}
```

Only the first 100 invalid rows are returned, while `invalid_row_count` reflects the total.
Imports over the configured byte or row limits return `413`/`422`.

## Evaluation metrics

Metrics are implemented as a reusable library (`backend/app/evaluation`) and are invoked
per example by experiment runs. They are **custom approximations**, not canonical RAGAS
metrics. See [EVALUATION.md](EVALUATION.md) for formulas, ranges, versions, and limitations.

## Experiments

Experiment routes require authentication and resolve ownership through
experiment → project → workspace; foreign resources return `404`.

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/v1/projects/{project_id}/experiments` | Create and enqueue an experiment |
| `GET` | `/api/v1/projects/{project_id}/experiments` | List experiments, newest first |
| `GET` | `/api/v1/experiments/{experiment_id}` | Read status, snapshot, aggregate metrics, counts |
| `GET` | `/api/v1/experiments/{experiment_id}/results` | List per-example results in dataset order |

Create body:

```json
{
  "dataset_id": "…",
  "name": "baseline retrieval",
  "retrieval_top_k": 5,
  "metrics": ["context_precision", "answer_similarity", "faithfulness"],
  "enable_llm_judge": false
}
```

`dataset_id` is required and must belong to the project. `name` is optional. `metrics` is
optional (defaults to all five) and must contain known names. `retrieval_top_k` is optional
(1–20). `enable_llm_judge` may only be enabled when the server has
`ENABLE_LLM_JUDGE=true` and a non-mock LLM provider. An empty dataset returns `422`.
Creating returns **202 Accepted** with the experiment in `queued` status:

```json
{
  "id": "…",
  "project_id": "…",
  "dataset_id": "…",
  "job_id": "…",
  "name": "baseline retrieval",
  "status": "queued",
  "config": {
    "snapshot_version": 1,
    "dataset": { "id": "…", "name": "RAG QA", "example_count": 12, "description": null },
    "retrieval": {
      "top_k": 5,
      "max_context_chars": 6000,
      "embedding_provider": "hash",
      "embedding_model": "hash-256",
      "embedding_dimension": 256
    },
    "llm": { "provider": "mock", "model": "deterministic-mock-v1", "temperature": 0.0 },
    "evaluation": {
      "metrics": ["context_precision", "answer_similarity", "faithfulness"],
      "enable_llm_judge": false,
      "metric_versions": { "context_precision": "context-precision-heuristic-v1" }
    }
  },
  "aggregate_metrics": null,
  "example_count": 12,
  "succeeded_count": 0,
  "failed_count": 0,
  "error": null,
  "started_at": null,
  "finished_at": null,
  "created_at": "…",
  "updated_at": "…"
}
```

The `config` snapshot is written once and is never updated. The worker transitions the
status to `running`, persists a result per example, then finishes as `succeeded` or
`failed`. Per-example provider failures are persisted with sanitised errors and do not
abort sibling examples; an experiment finishes `failed` when any example failed.
Unexpected job-level failures use the normal bounded retry/backoff. Re-running the same
experiment job is idempotent: an already-succeeded experiment is not recomputed, and result
positions are unique.

Aggregate metrics are computed over successful examples:

```json
{
  "metrics": {
    "context_precision": { "mean": 0.72, "min": 0.5, "max": 1.0, "count": 12 }
  },
  "duration_ms": 842.5
}
```

Per-example result entries include the snapshotted question/expected answer/metadata, the
generated answer, provider/model/usage, retrieval and generation timings, retrieved chunks,
per-metric results (score, method, version, evaluator model, details, optional error), and
a sanitised error when the example failed.

## Experiment comparison

### `GET /api/v1/experiments/compare`

Query parameters: `base_experiment_id` and `candidate_experiment_id` (both required UUIDs).
Both experiments must belong to the caller; otherwise `404`.

The response includes metric means and deltas, latency delta, statuses/counts, recursive
configuration differences, and per-example comparisons aligned by result position:

```json
{
  "base_id": "…",
  "candidate_id": "…",
  "base_name": "baseline",
  "candidate_name": "top-k 8",
  "base_status": "succeeded",
  "candidate_status": "succeeded",
  "same_dataset": true,
  "metric_deltas": [
    { "name": "answer_similarity", "base_mean": 0.71, "candidate_mean": 0.78, "delta": 0.07 }
  ],
  "base_latency_ms": 812.0,
  "candidate_latency_ms": 906.0,
  "latency_delta_ms": 94.0,
  "base_example_count": 12,
  "candidate_example_count": 12,
  "base_failed_count": 0,
  "candidate_failed_count": 0,
  "config_differences": [
    { "path": "retrieval.top_k", "base": 5, "candidate": 8 }
  ],
  "examples": [
    {
      "key": "position-0",
      "question": "…",
      "reference_context": null,
      "base_result": { "id": "…", "position": 0, "status": "succeeded", "question": "…", "answer": "…", "metrics": {}, "error": null },
      "candidate_result": { "…": "same shape" },
      "base_metrics": { "answer_similarity": 0.71 },
      "candidate_metrics": { "answer_similarity": 0.78 }
    }
  ]
}
```

## Dashboard

### `GET /api/v1/dashboard/stats`

Owner-scoped counts used by the dashboard:

```json
{
  "workspace_count": 1,
  "project_count": 2,
  "document_count": 5,
  "indexed_document_count": 4,
  "experiment_count": 6,
  "succeeded_experiment_count": 4,
  "failed_experiment_count": 1,
  "running_experiment_count": 0,
  "queued_experiment_count": 1
}
```

## Traces

### `GET /api/v1/projects/{project_id}/traces`

Optional query parameters: `kind` (`query` or `experiment_example`), `status`
(`succeeded`/`failed`), `experiment_id`, and `limit` (1–200, default 50). Returns traces
newest first.

### `GET /api/v1/traces/{trace_id}`

Returns a trace with ordered `events`. Trace payloads include question/answer,
provider/model/usage, retrieval/generation/latency timings, retry count, retrieved chunks,
and sanitised error text. Foreign traces return `404`.

```json
{
  "id": "…",
  "kind": "query",
  "status": "succeeded",
  "question": "…",
  "answer": "…",
  "retrieval_ms": 1.2,
  "generation_ms": 0.1,
  "latency_ms": 1.3,
  "retry_count": 0,
  "retrieved_chunks": [],
  "error": null,
  "events": [
    { "sequence": 0, "name": "retrieval", "status": "succeeded", "duration_ms": 1.2, "detail": { "chunk_count": 3 } },
    { "sequence": 1, "name": "generation", "status": "succeeded", "duration_ms": 0.1, "detail": { "provider": "mock", "model": "deterministic-mock-v1" } }
  ]
}
```

## Planned routes

None for M8. Future work is tracked in [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md).
