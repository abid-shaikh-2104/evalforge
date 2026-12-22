# Resume Bullets

Only claims supported by the repository. No benchmark numbers or fabricated impact metrics.
Pick 3–5 bullets and keep the phrasing honest.

## Project entry

**EvalForge — RAG evaluation and observability platform** (personal project)
React · TypeScript · FastAPI · Python · PostgreSQL/pgvector · SQLAlchemy · Docker

- Built a full-stack platform for evaluating retrieval-augmented generation systems:
  document ingestion, retrieval-grounded queries, reusable evaluation datasets, repeatable
  experiments, metric comparison, and per-request execution traces.
- Designed a modular FastAPI backend with service-layer ownership checks, Argon2/JWT auth,
  Alembic migrations, and a PostgreSQL-backed job queue with bounded retries, idempotency
  keys, and an optional SQS notification adapter with database fallback.
- Implemented custom, versioned RAG metrics (context precision/recall, faithfulness, answer
  similarity/relevancy) plus an optional LLM-as-a-judge path; documented them as
  approximations rather than RAGAS and recorded provider/model settings in immutable
  experiment snapshots.
- Built a React/TypeScript dashboard with TanStack Query for document/chunk inspection,
  dataset CSV import, experiment timelines and comparisons, and a trace inspector showing
  retrieval and generation events.
- Added a publicly demoable read-only mode: an idempotent seed task, short-lived demo
  sessions, server-enforced blocking of all mutating requests, optional closed registration,
  and a credential-free mock/hash provider default so visitors need no API keys.
- Hardened the service with per-IP and per-user rate limiting, request IDs, security
  headers, sanitized provider errors, and tests covering ownership, failure paths, queue
  retries/dead-letter behavior, and demo isolation.
- Prepared free-tier deployment assets and documentation for Supabase PostgreSQL + pgvector,
  a Render Docker web service, and Cloudflare Pages, including health checks, cold-start and
  free-tier caveats, and manual verification commands.

## Shorter variants

- Built and deployed a RAG evaluation platform with document ingestion, pgvector retrieval,
  custom metrics, experiment comparison, and trace inspection.
- Implemented a durable PostgreSQL job queue with retries, idempotency, and an SQS
  notification adapter, keeping the database as the source of truth.
- Added a read-only public demo with seeded data and server-side write blocking, enabling
  portfolio visitors to explore without accounts or API keys.
- Wrote failure-mode, security, API, data-model, architecture, and deployment documentation
  alongside the implementation.

## Do not claim

- "Reduced evaluation time by X%" or any fabricated performance/accuracy number.
- "Production-grade security" or "exactly-once processing."
- "Canonical RAGAS metrics" — the project uses documented custom heuristics.
- Uptime or availability guarantees — the public demo runs on free tiers that can sleep or
  pause.
- Support for arbitrary embedding models; the schema and provider are fixed at 256-dimension
  hashing vectors in this version.
