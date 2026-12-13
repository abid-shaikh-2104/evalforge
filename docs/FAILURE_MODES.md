# Failure modes

This document records how EvalForge behaves when dependencies or requests fail, and how
failures are surfaced. It complements the retry and security notes in
[ARCHITECTURE.md](ARCHITECTURE.md) and [SECURITY.md](SECURITY.md).

## Background jobs

| Failure | Behaviour |
|---|---|
| Handler raises | The transaction is rolled back, the job records sanitised error text, attempts increment, and the job is requeued with linear backoff until `JOB_MAX_ATTEMPTS`. |
| Attempts exhausted | The job is marked `failed` with `finished_at` and the last error. This is the dead-letter state; the SQS adapter also publishes the job id/error to `<queue>-dlq`. |
| Unknown job type | Treated as a handler failure and follows the normal retry/dead-letter path. |
| Worker crash mid-job | The job remains `running`. Automatic stale-lock reclamation is not implemented; requeue manually (documented limitation). |
| SQS publish fails | The database row is already committed and the API request still succeeds. The worker falls back to database polling, so the job is not lost. |
| SQS message lost/duplicated/early | The worker discards unusable messages and falls back to the database. Duplicate delivery is safe because handlers are idempotent. |
| Process restart | Queued jobs remain in PostgreSQL and are claimed after restart. |

## Document ingestion

| Failure | Behaviour |
|---|---|
| Unsupported type, invalid PDF/TXT, empty file | `422`; no document row is created. |
| Upload exceeds `MAX_UPLOAD_BYTES` | `413`; no document row is created. |
| Object storage unavailable during upload | Sanitised `502`; the document row is not committed. |
| Text extraction fails | Document and job are marked `failed` with sanitised error text. |
| Worker retries | Chunks are replaced, not appended, so retries do not duplicate chunks. |

## RAG queries and providers

| Failure | Behaviour |
|---|---|
| LLM unavailable/misconfigured | Sanitised `502` (`UpstreamProviderError`); no raw provider payload is logged or returned. |
| No relevant chunks | The mock provider still returns a grounded fallback; the response includes an empty or low-relevance chunk list. |
| Trace persistence failure | The request fails; traces are written in the same request path as the answer. |
| Rate limit exceeded | `429` with `Retry-After`; the response body contains no internal details. |

## Experiments

| Failure | Behaviour |
|---|---|
| Dataset empty at creation | `422`; no experiment is queued. |
| One example fails | The failure is persisted on that result row, sibling examples continue, and the experiment finishes `failed` with a summary error. |
| Job-level failure | Bounded retry; each attempt replaces prior result rows for the experiment. |
| Duplicate job delivery | An already-succeeded experiment is a no-op; results are not duplicated. |
| Dataset edited after creation | Execution reads current examples; the immutable config retains creation-time counts and result rows snapshot the executed text. |
| Dataset deleted | Blocked with `409` while an experiment references it. |

## API, auth, and database

| Failure | Behaviour |
|---|---|
| Missing/invalid JWT | `401` with `WWW-Authenticate: Bearer`. |
| Foreign resource | `404` (existence is not leaked). |
| Database unavailable | Health endpoint reports failure; API requests return sanitised `5xx`. |
| Validation failure | FastAPI `422` with field locations; provider keys and internal paths are not included. |
| Rate limiting | In-process sliding window for auth (per client IP) and cost-bearing endpoints (per user). Multi-process deployments should move limiter state to Redis or an API gateway. |

## Public demo and startup seed

| Failure | Behaviour |
|---|---|
| Demo disabled (`DEMO_ENABLED=false`) | `GET /demo` reports `enabled=false`; `POST /demo/session` returns `404`; the landing page hides the entry. |
| Demo not seeded | `GET /demo` reports `seeded=false`; `POST /demo/session` returns `503`; the landing page disables the button. |
| Demo token expired/invalid | Normal `401`; the frontend clears the stored token and asks the visitor to restart the demo. |
| Demo write attempt | `403` from the shared auth dependency, regardless of the route. |
| `DEMO_EMAIL` belongs to a non-demo user | The seed raises a clear error and creates nothing; choose another email or remove the conflict. |
| Seed fails at startup | The exception is logged and the API still starts; `/demo` reports unavailable instead of crashing the health endpoint. |
| Registration closed | `POST /auth/register` returns `403`; existing accounts can still sign in. |
| Hosted cold start | The free instance may take time to wake; the first request is slow but no data is lost. |

## Frontend

| Failure | Behaviour |
|---|---|
| API unreachable | TanStack Query surfaces an error state; the UI keeps previously loaded data where possible. |
| `429` | The API error message is displayed; retry after the advertised delay. |
| Long-running experiment | The panel polls until a terminal status; the execution timeline shows queued/running/succeeded/failed. |

## Known gaps

- No automatic stale `running` job reclamation after a hard crash.
- No trace retention/cleanup policy; traces accumulate.
- Rate limiting is per process, not shared across replicas.
- Uploaded content is not malware-scanned.
