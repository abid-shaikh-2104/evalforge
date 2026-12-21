# Interview Notes

Concise answers and trade-offs for discussing EvalForge. Keep claims tied to the code.

## 60-second overview

EvalForge is a modular monolith for evaluating RAG systems. A FastAPI backend owns identity,
ingestion, retrieval, datasets, experiments, metrics, and traces; a separate worker executes
queued ingestion and experiment jobs. The React frontend is a dashboard over the same REST
API. PostgreSQL + pgvector is both the application database and the default job queue. The
public demo uses a seeded user and a server-enforced read-only mode, so visitors can explore
real rows without an account, API key, or worker.

## Architecture decisions

### Why a modular monolith instead of microservices?

The domain is tightly coupled: experiments need datasets, retrieval, providers, jobs, and
traces. One deployable backend plus one worker keeps transactions and ownership simple and
avoids distributed failure modes that would add no portfolio value. The code is split by
domain module so it could be extracted later if scale required it.

### Why PostgreSQL for the queue?

The jobs table is the source of truth, which gives durable enqueueing in the same database as
the domain rows. Polling with `FOR UPDATE SKIP LOCKED`-style claiming is sufficient for this
scale, and it keeps the free-tier deployment simple. SQS is an optional notification channel,
not a second source of truth; the worker falls back to database polling and discards stale or
malformed messages. That choice trades latency for correctness and avoids dual-write drift.

### Why mock and hash providers by default?

The project must be demoable with no paid service or external API key. The hash embedding
provider and mock LLM are deterministic, CPU-only, and credential-free. They are explicitly
documented as approximations, not semantic models. Groq is optional for hosted generation;
startup fails fast if it is selected without a key.

### Why custom metrics instead of RAGAS?

The [project blueprint](PROJECT_BLUEPRINT.md) forbids mislabeling simplified metrics as
canonical RAGAS. The implementation
has documented heuristic context precision/recall and faithfulness, embedding-cosine answer
similarity/relevancy, and an optional LLM judge that is off by default. Metric versions and
the judge model/prompt version are recorded so results are interpretable and reproducible.

### How is the public demo isolated?

The seeded user has `is_demo=true` and an unguessable random password. Demo session endpoint
issues a short-lived JWT; `get_current_user` rejects all non-GET/HEAD/OPTIONS requests for
that user. The frontend also disables mutations and labels sample data, but the API is the
authority. Registration can be closed with `ALLOW_REGISTRATION=false`, and the seed refuses
to overwrite a non-demo account with the configured email. The read-only demo needs no
worker, storage bucket, or provider key.

### How is multi-tenancy enforced?

Ownership is resolved through the service layer for every resource, not just the route
handler. Queries join through workspace ownership, foreign resources return `404` to avoid
leaking existence, and comparison requires ownership of both experiments. The demo write
block sits in the shared auth dependency so it covers existing and future mutating routes.

## Failure handling

- **Retries:** bounded attempts with backoff; exhausted jobs become terminal `failed` and,
  in SQS mode, are published to a dead-letter queue.
- **Idempotency:** jobs have idempotency keys; handlers skip already-indexed documents and
  already-succeeded experiments, and replace chunks/results rather than duplicating them.
- **At-least-once delivery:** explicitly not exactly-once. Duplicate work is bounded by the
  idempotent handlers.
- **Stale running jobs:** not automatically reclaimed yet; documented as a known limitation.
- **Provider failures:** sanitized `502` responses; raw upstream bodies and credentials are
  not logged or returned.
- **Request correlation:** every response carries `X-Request-ID`, and logs include it.

## Security trade-offs

- JWTs live in `localStorage`, which is simple but not ideal against XSS; there is no refresh
  or revocation flow yet. HttpOnly cookies would be the next step.
- Rate limiting is in-process, so multi-replica deployments need Redis or a gateway. That is
  documented rather than hidden.
- No malware scanning for uploads; upload validation covers type, size, magic bytes, UTF-8,
  and filename sanitization.
- The demo token is short-lived and read-only, but it is still a bearer token; treat the
  public demo as untrusted input and keep the account data non-sensitive.
- Security headers are applied at the API; Cloudflare Pages `_headers` adds basic browser
  hardening for the static app.

## Testing strategy

- `pytest` against a dedicated PostgreSQL test database, with each test rolled back.
- Coverage includes auth/ownership, ingestion, datasets/imports, evaluation metrics,
  experiments, comparison, traces, queue adapters, rate limiting, middleware, and demo mode.
- Failure-path tests cover retries, dead-letter behavior, malformed/stale SQS messages, and
  read-only enforcement.
- Frontend checks: `npm run lint` and `npm run build` (TypeScript project build + Vite).
- Alembic `check` is used to verify no schema drift.

## What I would improve next

1. Refresh tokens/revocation and HttpOnly cookie storage.
2. Shared rate limiting and job claiming if the API scales beyond one instance.
3. Real embedding/LLM providers behind the same interfaces, with cost controls and caching.
4. Trace retention/cleanup and pagination at scale.
5. A background worker option on a host that supports long-running processes, so the public
   demo could be writable without exposing expensive jobs.
6. Replace custom heuristics with validated evaluation methods while keeping the current
   metrics clearly labeled.

## Likely follow-up questions

**Why not use Celery/Redis?** PostgreSQL already provides durability and transactional
enqueue; adding Redis would duplicate infrastructure. The queue abstraction allows a different
backend, and SQS is implemented as a notification layer.

**How do you prevent a visitor from draining the free tier?** The demo account cannot enqueue
jobs or call query/experiment endpoints; session creation is rate-limited; registration can be
closed; provider defaults are credential-free.

**How do you know retrieval is scoped correctly?** The search joins chunks to documents to the
caller's project and the service layer verifies ownership; tests cover cross-user access.

**What happens if the worker dies mid-job?** Delivery is at-least-once; a stale `running` row
needs manual requeue today. This is listed as a limitation rather than hidden.

**How do you keep experiment results reproducible?** The experiment stores an immutable
configuration snapshot (dataset, top-k, providers, metrics, judge settings) and per-example
results; metric versions are recorded.
