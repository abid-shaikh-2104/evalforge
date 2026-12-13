# Security

Security is part of the build, not a final cosmetic pass. This document records implemented
controls and the M8 review, including public-demo isolation.

## Implemented controls

### Identity and authorisation

- Password hashing with Argon2 via `pwdlib`.
- JWT bearer authentication with short-lived access tokens (HS256, 30 min default).
- Ownership/authorisation checks on every workspace, project, document, query, dataset,
  example, experiment, result, comparison, trace, and dashboard route; foreign resources
  return `404` to avoid leaking their existence.
- Dashboard counts and trace queries are scoped through the authenticated user's
  workspaces. Comparison requires ownership of both experiments.
- Access tokens are required for all non-health endpoints.

### Input and resource limits

- Pydantic validation for request bodies (bounded question length, top-k, names, example
  fields, metric allow-list, judge gate).
- Upload validation: extension allow-list, size limit, PDF magic bytes, UTF-8 check, and
  filename sanitisation before storage keys are built.
- CSV import validation: UTF-8/BOM handling, extension/byte/row limits, header and
  duplicate-header checks, per-row validation, metadata JSON validation, and duplicate
  suppression.
- In-process sliding-window rate limiting:
  - registration/login: per client IP (`RATE_LIMIT_AUTH_PER_WINDOW`);
  - query, document upload, experiment creation, and CSV import: per authenticated user
    (`RATE_LIMIT_EXPENSIVE_PER_WINDOW`).
  - Exceeded limits return `429` with `Retry-After`. Limiter state is per process, so
    multi-replica deployments need a shared store or gateway-level limiting.

### Data and provider handling

- Documents are stored under owner-scoped keys and are only readable through authorised
  API routes; objects are not served directly.
- Retrieval is scoped to the caller's project, so a query cannot surface another user's
  chunks even if embeddings are similar.
- LLM and embedding providers are behind abstractions; provider keys are read only from
  environment variables and are never returned. Upstream failures surface as sanitised
  `502` errors, and raw provider responses are not logged.
- Experiment configuration snapshots record provider/model names and settings but never API
  keys or credentials. Per-example failures persist sanitised error text only.
- Traces record retrieval/generation timings, provider/model/usage, retrieved chunks, and
  sanitised errors. They are owner-scoped and do not include provider credentials.
- Secrets only via environment variables; `.env` is git-ignored and `.env.example` contains
  no real secrets.

### Transport and response hardening

- CORS restricted to configured origins.
- Security headers on every response: `X-Content-Type-Options: nosniff`,
  `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, a restrictive
  `Permissions-Policy`, and `Cross-Origin-Resource-Policy: same-site`. API responses also
  send `Content-Security-Policy: default-src 'none'`. HSTS is added only on HTTPS.
- Every response carries `X-Request-ID` (client-supplied or generated) and logs include the
  same id, which aids incident correlation without logging request bodies or tokens.
- Health failures are sanitised; exception details are not returned.

### Queue hardening

- PostgreSQL remains the source of truth for jobs; SQS is a notification channel only.
- SQS mode discards malformed/stale messages and relies on the database fallback, so a lost
  or early message cannot strand a committed job.
- Retries are bounded; exhausted jobs are marked failed and, in SQS mode, published to a
  dead-letter queue.
- AWS credentials/endpoints come from the environment; LocalStack credentials are local
  placeholders only.

### Public demo isolation

- The public demo uses a normal user row with `is_demo=true` and a randomly generated
  password that is never exposed, so the demo account cannot be logged into through the
  password flow.
- `get_current_user` rejects every non-GET/HEAD/OPTIONS request for demo users with `403`.
  This is enforced server-side for all current and future mutating routes, not just hidden
  in the UI.
- Demo sessions are short-lived (`DEMO_TOKEN_EXPIRE_MINUTES`, default 60) and issued only
  when `DEMO_ENABLED=true` and the seed exists. Session creation is rate-limited per client
  IP.
- `ALLOW_REGISTRATION=false` closes account creation on the public deployment. The seed
  refuses to proceed if `DEMO_EMAIL` is already owned by a non-demo account.
- The demo is read-only, uses the deterministic hash/mock providers, and cannot enqueue
  document or experiment jobs. A worker is not required for the hosted demo.
- Seeded data is clearly labelled in the UI ("Sample data" / read-only notes), and the
  landing page only offers the demo when the status endpoint reports it is seeded.

## Security review notes (M8)

- Verified the demo enforcement is in the shared authentication dependency, so it covers
  workspaces, projects, documents, datasets, examples, queries, experiments, and traces.
- Verified registration can be disabled and that the seed is idempotent and refuses to
  overwrite a non-demo account with the configured email.
- Verified the frontend disables mutation controls for demo sessions but does not rely on
  that alone; the API remains the authority.
- Verified no new secrets are required for the hosted demo (mock/hash providers, no bucket,
  no worker).

## Security review notes (M7)

- Verified that comparison, trace detail/list, dashboard stats, experiment results, and
  query routes all use the service-layer ownership helpers.
- Verified that job payloads contain ids only, not user content or credentials.
- Verified that error messages returned to clients are sanitised and that provider failures
  do not echo upstream bodies.
- Verified that rate-limit keys do not include tokens or emails (client IP for auth,
  internal user id for cost-bearing operations).
- Verified `alembic check` reports no schema drift and no secrets are committed.

## Known limitations

- No malware/content scanning for uploaded files.
- No refresh-token or revocation flow; access tokens live in `localStorage`.
- Rate limiting is per process and in-memory.
- No automatic stale `running` job reclamation; manual requeue is required after a hard
  worker crash.
- No trace retention policy; trace rows accumulate.
- This project is **not** claimed to be production-secure. The review above is scoped to the
  implemented application and its documented deployment topology.
