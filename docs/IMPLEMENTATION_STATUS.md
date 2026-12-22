# Implementation Status

## Current milestone

**M8 — Deployment and Portfolio** — implemented, verified locally, and deployed live
(https://evalforge.pages.dev).

## Completed (M8)

- Public read-only demo mode:
  - `users.is_demo` (migration `9d4b1c7e2a55`) with settings `DEMO_ENABLED`,
    `DEMO_EMAIL`, `DEMO_TOKEN_EXPIRE_MINUTES`, `ALLOW_REGISTRATION`, and
    `SEED_DEMO_ON_STARTUP` (`backend/app/models/identity.py`, `backend/app/core/config.py`).
  - `GET /api/v1/demo` status and rate-limited `POST /api/v1/demo/session` issuing a
    short-lived token for the seeded user (`backend/app/api/v1/demo.py`,
    `backend/app/services/demo.py`).
  - `get_current_user` rejects every non-GET/HEAD/OPTIONS request for demo users with `403`,
    so the write block covers all current and future mutating routes
    (`backend/app/api/deps.py`).
  - Registration returns `403` when `ALLOW_REGISTRATION=false`
    (`backend/app/api/v1/auth.py`).
- Idempotent demo seed (`backend/app/seed_demo.py`):
  - Creates a demo user, workspace, support project, three indexed documents with chunks and
    hash embeddings, a four-example dataset, two completed experiments, and query traces.
  - `--reset` deletes and recreates the demo account through cascades.
  - Refuses to overwrite a non-demo account that owns `DEMO_EMAIL`.
  - Can run on startup through the FastAPI lifespan (`SEED_DEMO_ON_STARTUP=true`).
- Frontend demo UX:
  - Landing page reads `/demo` status and offers **Explore the demo** only when seeded.
  - Auth context stores the demo flag, shows a **Sample data** badge/read-only banner, and
    provides an exit action.
  - Query, document, dataset, and experiment panels disable or hide mutation controls in
    demo mode while preserving read access to seeded data, comparisons, and traces.
- Deployment and portfolio assets:
  - `render.yaml` free-tier API blueprint (Docker, migrations, health check, demo env,
    registration closed, mock/hash defaults).
  - Cloudflare Pages `_redirects` (SPA fallback) and `_headers` (basic browser hardening).
  - Backend image honours `$PORT` for hosted platforms.
  - `docs/DEPLOYMENT.md` covers Supabase pgvector, Render, Cloudflare Pages, seeding,
    verification commands, optional storage/worker, and free-tier caveats.
  - New `docs/DEMO_SCRIPT.md`, `docs/INTERVIEW_NOTES.md`, and `docs/RESUME_BULLETS.md`.
  - README now includes a Mermaid architecture diagram, demo instructions, and links to
    the portfolio deliverables.
  - Captioned, silent walkthrough recorded from the live demo at
    `docs/demo/evalforge-demo.mp4`; social preview image at
    `docs/screenshots/social-preview.png`; scheduled `.github/workflows/keepalive.yml`
    pings `/api/v1/health` every 10 minutes to keep Render warm and Supabase active.
- Tests: `backend/tests/test_demo.py` covers status/session, seeded navigation, read-only
  rejection, registration closure, idempotent/resettable seed, and seeded document/dataset
  counts.
- Documentation updated: API, data model, architecture, deployment, security, README,
  `.env.example`, and `docker-compose.yml`.

## Completed (M7)

- Queue backend abstraction with a factory (`backend/app/jobs/queue.py`) and
  `QUEUE_BACKEND=database|sqs`; document uploads, experiment creation, and the worker all
  resolve the same `JobQueue` implementation.
- SQS/LocalStack adapter (`backend/app/jobs/sqs.py`): publishes a job-id notification,
  keeps PostgreSQL as the source of truth, long-polls with a configurable wait time and
  visibility timeout, discards malformed/stale messages, and falls back to database polling
  when a notification is lost, duplicated, early, or unpublished.
- Retry and dead-letter handling: bounded attempts, linear backoff, sanitised error text,
  terminal `failed` state, and an SQS `<queue>-dlq` publication when attempts are exhausted.
- In-process sliding-window rate limiting (`backend/app/core/rate_limit.py`) for
  registration/login (per client IP) and query, upload, experiment-creation, and CSV-import
  endpoints (per user), returning `429` with `Retry-After`.
- Request-context and security-header middleware (`backend/app/core/middleware.py`):
  `X-Request-ID` propagation into structured logs, `nosniff`, `DENY` framing,
  `no-referrer`, restrictive `Permissions-Policy`, `Cross-Origin-Resource-Policy`, API
  `Content-Security-Policy`, and HTTPS-only HSTS.
- Failure-path and security tests (`backend/tests/test_hardening.py`) covering database
  retry/exhaustion, unknown job types, SQS publish/claim/acknowledge/reject/DLQ, lost and
  malformed notifications, duplicate enqueue suppression, security headers/request ids, and
  both rate-limit classes; ownership checks extended to comparison, traces, dashboard, and
  query routes (`backend/tests/test_ownership.py`).
- Documentation: new `docs/FAILURE_MODES.md`; updated architecture, API, deployment,
  security, README, and `.env.example` for the queue backend, rate limiting, headers, and
  observability.

## Completed (M6)

- Aggregated dashboard statistics endpoint (`GET /dashboard/stats`) covering workspaces,
  projects, documents (total/indexed), and experiment status counts, scoped to the
  authenticated owner (`backend/app/api/v1/dashboard.py`). The dashboard renders these with
  live polling instead of placeholder/derived counts.
- Experiment comparison endpoint (`GET /experiments/compare?base_experiment_id=…&candidate_experiment_id=…`)
  returning metric means and deltas, latency delta, status and example/failure counts,
  recursive configuration differences, and a per-example comparison aligned by result
  position (`backend/app/api/v1/experiments.py`, `backend/app/schemas/experiment.py`).
- Comparison UI with base/candidate selectors, metric-delta table, configuration diff list,
  status/summary cards, and per-example base/candidate answers, scores, and errors
  (`frontend/src/components/ExperimentComparison.tsx`).
- Persisted execution traces: `traces` and `trace_events` models and migration
  `7c1f9a2b3d40`; query answers and every experiment example now record retrieval/generation
  events, timings, provider/model/usage, retrieved chunks, and sanitised errors
  (`backend/app/services/traces.py`).
- Trace listing and detail endpoints with owner scoping, filtering by project, experiment,
  kind, and status (`backend/app/api/v1/traces.py`); query responses expose `trace_id`.
- Execution timeline in the experiment detail view and a trace inspector panel listing query
  and experiment traces with expandable events, timings, chunks, and errors
  (`frontend/src/components/ExecutionTimeline.tsx`,
  `frontend/src/components/TraceInspector.tsx`).
- Pytest coverage for comparison deltas/config differences/ownership, dashboard counts, and
  query/experiment trace recording and detail (`backend/tests/test_observability.py`).

## Completed (M5)

- `experiments` and `experiment_results` models with UUID keys, project/dataset ownership,
  a nullable job link, immutable JSONB configuration snapshots, aggregate metrics,
  unique result positions, and snapshot fields that preserve example text after edits
  (`backend/app/models/experiments.py`); migration `54eb2ffa6d12`.
- Experiment creation API that validates dataset ownership, non-empty datasets, selected
  metrics, top-k bounds, and the server-side LLM-judge gate. Configuration records dataset
  metadata, retrieval settings, embedding/LLM providers and models, metrics, judge state,
  and metric versions; it is written once and never updated.
- Asynchronous `run_experiment` job handler using the existing queue. Execution reuses
  retrieval, generation, and evaluation, persists per-example answers/timings/chunks/metrics,
  sanitises per-example failures, and continues processing sibling examples.
- Aggregate metrics over successful examples (mean/min/max/count) plus duration and
  success/failure counts. Experiments finish `succeeded` only when every example succeeded;
  otherwise they finish `failed` with a summary error and inspectable per-example errors.
- Idempotency: an already-succeeded experiment is a no-op, retries replace result rows, and
  `(experiment_id, position)` is unique. Unexpected job errors use bounded retry/backoff.
- Dataset deletion is blocked with `409` when experiments reference it.
- Frontend experiment panel: dataset/top-k/metric selection, launch, polled history and
  detail, aggregate metric cards, per-example answers/metrics/errors, and retrieved chunks
  (`frontend/src/components/ExperimentsPanel.tsx`).
- Pytest coverage for snapshots, successful execution and aggregation, duplicate delivery,
  partial failures, ownership, validation, deletion conflicts, and job retry.

## Completed (M4)

- `datasets` and `dataset_examples` models with UUID keys, project/dataset cascades,
  per-project unique dataset names, JSONB example metadata, and indexed foreign keys
  (`backend/app/models/datasets.py`); migration `5a8b57dc1c03`.
- Dataset CRUD API with ownership enforced through dataset → project → workspace, including
  case-insensitive duplicate-name handling (`backend/app/services/datasets.py`).
- Example create/list/update/delete API with field-length and non-blank validation.
- Reporting CSV import: UTF-8/BOM handling, extension and byte/row limits, header normalisation,
  required/duplicate-header checks, per-row validation, metadata JSON parsing, duplicate
  suppression, and line-numbered invalid-row reports. Valid rows import even when others
  fail.
- Evaluation library with five documented metrics: context precision/recall (custom token
  heuristics), answer similarity/relevancy (embedding cosine), and faithfulness (token
  support) (`backend/app/evaluation`).
- Optional LLM-as-a-judge for faithfulness/relevancy, disabled by default and skipped for
  the mock provider. Judge output is parsed strictly, failures fall back to heuristics, and
  results record method, metric version, evaluator model, and prompt version.
- Frontend dataset manager: create/delete datasets, CSV import with result and invalid-row
  reporting, example list with metadata, manual example creation, and example deletion
  (`frontend/src/components/DatasetsPanel.tsx`).
- Pytest coverage for dataset/example CRUD, duplicate names, CSV validity/duplicates/limits,
  ownership boundaries, metric formulas, judge success/fallback, and evaluator metadata.

## Completed (M3)

- Embedding provider abstraction with a deterministic, CPU-only hashing implementation
  (token + bigram hashing, signed accumulation, L2 normalisation). Requires no credentials
  (`backend/app/providers/embeddings.py`).
- `document_chunks.embedding` (`vector(256)`) with an HNSW cosine index; migration
  `2ea27582d528` also ensures the pgvector extension exists.
- Ingestion now computes and stores embeddings for every chunk in the same transaction that
  replaces chunks.
- Cosine-similarity retrieval scoped through project → workspace ownership, returning
  chunk content, filename, index, and score (`backend/app/retrieval/search.py`).
- Prompt construction with numbered context, a grounding system instruction, and a
  configurable context-length cap (`backend/app/retrieval/prompt.py`).
- LLM provider abstraction with a deterministic, context-grounded mock (default) and a
  hosted Groq adapter over the OpenAI-compatible chat completions API
  (`backend/app/providers/llm.py`).
- Provider failures are sanitised and returned as `502` (`UpstreamProviderError`); secrets
  are read from the environment only and startup fails fast if `LLM_PROVIDER=groq` has no
  key.
- Query endpoint `POST /projects/{project_id}/query` returning answer, provider/model,
  usage, timing, and ranked source chunks (`backend/app/api/v1/query.py`).
- Frontend "Ask the project" panel with grounded answer, source chunks, similarity scores,
  and provider/latency metadata (`frontend/src/components/QueryPanel.tsx`).
- Pytest coverage for embedding determinism/normalisation/ranking, prompt construction,
  mock determinism, retrieval relevance, top-k, ownership, blank-question validation,
  empty-project behaviour, and provider-failure mapping.

## Completed (M2)

- `documents`, `document_chunks`, and `jobs` models with UUID keys, cascades, indexes,
  unique chunk positions, and a unique job idempotency key
  (`backend/app/models/documents.py`, `backend/app/models/jobs.py`).
- Alembic migration `f5c224737853` for the ingestion schema.
- Object storage abstraction (`backend/app/storage`) with an S3-compatible backend that
  lazily creates the bucket, used against LocalStack locally.
- Upload validation: extension allow-list (`.pdf`, `.txt`), size limit, PDF magic-byte
  check, and UTF-8 validation for text files.
- Text extraction (pypdf for PDF, UTF-8 decode for TXT), whitespace cleaning, and
  size/overlap chunking.
- PostgreSQL-backed job queue with `SELECT … FOR UPDATE SKIP LOCKED` claiming,
  idempotency keys, bounded attempts, retry backoff, and recorded errors.
- Idempotent `process_document` handler that replaces chunks in one transaction and marks
  documents `indexed` or `failed`.
- Worker loop that polls the queue and shuts down cleanly on SIGTERM/SIGINT.
- Document API: upload, list by project, get, delete, and list chunks, all ownership
  checked through project → workspace.
- Frontend documents panel: upload PDF/TXT, live status polling, chunk inspection, delete.
- Pytest coverage for upload/processing (TXT and PDF), invalid files, size limits, failure
  recording, job idempotency, ownership boundaries, and delete cleanup.

## Completed (M0–M1, retained)

- FastAPI app factory, validated configuration, health endpoint with pgvector check.
- SQLAlchemy engine/session management; Alembic migrations applied on API startup.
- Users, workspaces, projects with Argon2 password hashing and JWT bearer auth.
- Ownership-enforcing service layer and project/workspace CRUD.
- Frontend auth flow, login/register, and protected dashboard.
- Docker Compose: PostgreSQL + pgvector, Redis, LocalStack (S3/SQS), API, worker,
  frontend; CI for backend and frontend.

## Verification results (local)

- Backend tests: `uv run pytest` → **70 passed**.
- Backend lint/format: `uv run ruff check .` and `uv run ruff format --check .` →
  **passed**.
- Alembic: `upgrade head` → `9d4b1c7e2a55`; `alembic check` → no pending operations.
- Frontend: `npm run lint` and `npm run build` → **passed**.
- Demo verification: `python -m app.seed_demo --reset` seeded 3 documents and 4 examples;
  a second run was a no-op; `/api/v1/demo` reported `seeded=true`; a demo session listed
  the seeded project, 2 succeeded experiments, and 11 traces; a write attempt returned
  `403`; registration returned `403` with `ALLOW_REGISTRATION=false`.
- Live (Docker Compose): M5 live verification below remains valid. Docker was unavailable
  in the M7/M8 verification environment, so the SQS adapter was additionally smoke-tested
  against moto's in-process SQS emulator (publish, claim, acknowledge, reject, and
  dead-letter delivery).
- Live (hosted): frontend at https://evalforge.pages.dev (Cloudflare Pages), API at
  https://evalforge-api-l9g1.onrender.com (Render free web service), database on Supabase
  PostgreSQL + pgvector. Verified: API health reports `ok` with `pgvector: true`; migrations
  and the demo seed ran on startup; `/api/v1/demo` reports `seeded=true` and
  `registration_enabled=false`; a real browser loaded the landing page, entered the demo,
  and rendered the seeded dashboard (3/3 documents indexed, 2/2 experiments passed); a demo
  write returned `403`, registration returned `403`, and CORS allows the Pages origin.
- Live (Docker Compose): API, worker, and frontend rebuilt and healthy. Two documents were
  indexed; a CSV imported 2 examples with 1 duplicate skipped; an experiment ran to
  `succeeded` with 2/2 examples, all five aggregate metrics, contents, and persisted
  metadata. The configuration snapshot was byte-for-byte unchanged after execution.
  Replaying the completed job succeeded without duplicating results (2 before/after), and
  deleting the source dataset returned `409`. Frontend and health checks returned `200`.

## Known issues / notes

- **LocalStack pinned to `3.8.1`.** Newer `latest` images require a paid auth token, which
  would violate the no-paid-services constraint.
- Redis remains unused. The queue is PostgreSQL-backed by default with an SQS notification
  adapter; the SQS path is unit-tested and was smoke-tested against moto's in-process SQS
  emulator, but has not been exercised against a live LocalStack instance in this
  environment.
- Rate limiting is per-process and in-memory; a multi-replica deployment needs a shared store
  or gateway-level limiting.
- The public read-only demo is enforced through a demo-user flag and short-lived bearer
  token. It requires a seeded database; if the seed is missing, `/demo/session` returns
  `503` and the landing page hides the entry point. The demo is hosted at
  https://evalforge.pages.dev and recorded in `docs/demo/evalforge-demo.mp4`.
- `SEED_DEMO_ON_STARTUP` is suitable for a single free-tier instance. Multiple instances
  starting simultaneously rely on the seed's idempotency and the unique email constraint;
  run the seed once as a release step if scaling.
- The hosted demo intentionally has no worker or object storage. A free-tier Render
  deployment cannot run a background worker, so writable uploads/experiments require a
  different host or a local worker.
- Chunking is character-based with paragraph/word-aware boundaries.
- Embeddings are lexical hashing vectors, not a semantic model. The vector column is fixed
  at 256 dimensions, so a hosted embedding provider with a different width would require a
  migration. Hosted embeddings are not wired up yet.
- The default LLM is a deterministic mock; hosted answers require `LLM_PROVIDER=groq` and a
  `GROQ_API_KEY`.
- Evaluation metrics are custom approximations, not canonical RAGAS metrics; results are
  now persisted per example. Failed examples are excluded from aggregates.
- The optional LLM judge is disabled by default and skipped for the mock provider. Judge
  output is not ground truth and can be prompt-sensitive.
- Experiment execution reads the dataset's examples when the worker starts. If a dataset is
  edited between creation and execution, the run reflects the later rows while the immutable
  config retains the creation-time example count; result rows snapshot the executed text.
- Per-example provider failures are persisted and do not trigger a job retry; only unexpected
  job-level errors use bounded retry/backoff. Retries replace prior result rows.
- Failed experiments are visible via experiment status/error/results while the underlying
  queue job is acknowledged as succeeded; the linked `job_id` supports diagnostics.
- Traces retain retrieved chunk contents; dashboards and trace views are owner-scoped but
  trace payloads are not additionally redacted beyond provider-error sanitisation.
- There is no trace retention or cleanup policy yet; the trace list is capped per request
  (default 50, max 200) but rows accumulate indefinitely.
- Experiment comparison aligns examples by result position and derives selected metrics from
  both configurations; cross-dataset comparisons are labelled but not blocked.
- CSV import reports only the first 100 invalid rows while counting all of them; examples
  have no database-level question uniqueness constraint (duplicates are suppressed during
  import, not manual creation).
- The worker uses a simple polling loop with a configurable interval; busy-wait or
  LISTEN/NOTIFY optimisation is deferred.
- Stale `running` jobs after a hard crash are retried only when manually requeued; there is
  no automatic lock-timeout reclaim yet.
- Access tokens are stored in `localStorage`; no refresh-token or revocation flow yet.
- The committed `backend/Dockerfile` installs online (used by CI/deploy). An offline build
  variant (`Dockerfile.offline` + `docker-compose.offline.yml`, git-ignored, using a host
  wheelhouse) exists for environments without reliable image-build networking; its
  wheelhouse must be regenerated after dependency changes.

## Decisions

- Modular monolith + separate worker process.
- Python 3.12 pinned; uv for dependency management.
- JWT HS256 bearer tokens with 30-minute expiry by default; Argon2 password hashing.
- Ownership enforced in the service layer so API, worker, and tests share one rule set.
- S3-compatible storage abstraction from the start (LocalStack locally, real S3 hosted).
- PostgreSQL-backed queue for M2; SQS notification adapter, shared handler logic, bounded
  retries, and dead-letter publication in M7.
- Deterministic hashing embeddings as the keyless default; provider abstraction allows a
  hosted implementation later.
- Groq as the initial hosted LLM provider; deterministic mock provider for local/test use.
- Fixed 256-dimension vector column with HNSW cosine indexing.
- Datasets are project-scoped with unique names; examples are reusable across experiments.
- CSV import is partial and reporting: valid rows are inserted, duplicates skipped, and
  invalid rows returned with line numbers.
- Metrics are transparent custom approximations with recorded method/version/model; no
  RAGAS compatibility is claimed.
- LLM judge is optional and off by default; heuristic fallback keeps evaluation robust.
- Experiment configurations are immutable JSONB snapshots written at creation; per-example
  results snapshot the executed inputs and persist provider/model/usage, timings, chunks,
  metric versions, and sanitised errors.
- Experiments run asynchronously through the shared database queue with an idempotency key,
  unique result positions, and bounded retry/backoff for unexpected failures.
- Per-example failures do not abort the experiment; the experiment is marked failed if any
  example failed, while successful scores are aggregated.
- Datasets referenced by experiments cannot be deleted; this preserves historical runs.
- Execution traces are persisted as a `traces` row plus ordered `trace_events` in PostgreSQL;
  experiment traces link to experiment and result rows and cascade on deletion.
- Tailwind with small custom components (no component library).
- LocalStack pinned to the last free community release (3.8.1).
- Public demo is a normal seeded user with `is_demo=true`; the shared auth dependency blocks
  all non-GET requests, so read-only enforcement is not duplicated per route.
- Demo sessions are short-lived bearer tokens; registration can be closed independently;
  the seed is idempotent and refuses to overwrite a non-demo email.
- The hosted demo uses only keyless defaults (hash embeddings + mock LLM) and needs no
  worker or bucket; writable mode remains available with the documented optional services.
- Free-tier deployment documentation uses Supabase + Render + Cloudflare Pages; no provider
  is auto-provisioned and no paid service is required.

## Next milestone

**None — M0–M8 complete, deployed live at https://evalforge.pages.dev, and recorded in
[docs/demo/evalforge-demo.mp4](demo/evalforge-demo.mp4).** Optional polish remaining: upload
`docs/screenshots/social-preview.png` in GitHub repository settings (social preview can only
be set from the web UI) and keep the scheduled keepalive workflow enabled.
