# Deployment

> Status: M8 adds a public read-only demo mode, an idempotent seed task, and
> hosted-deployment assets (`render.yaml`, Cloudflare Pages redirects). The project
> is deployed on free tiers — see [Live deployment](#live-deployment).

## Live deployment

| Component | Provider | URL |
|---|---|---|
| Frontend (static React build) | Cloudflare Pages | https://evalforge.pages.dev |
| API (FastAPI, Docker) | Render free web service | https://evalforge-api-l9g1.onrender.com |
| PostgreSQL + pgvector | Supabase free project | private (`DATABASE_URL` on Render) |

Both frontend and API deploy automatically on every push to `main`. The Render service
runs `alembic upgrade head` and seeds the demo on startup, sleeps after 15 minutes without
traffic (30–60s cold start), and has registration disabled (`ALLOW_REGISTRATION=false`).
`CORS_ORIGINS` on Render is set to `https://evalforge.pages.dev`.

### Keeping free tiers warm

`.github/workflows/keepalive.yml` runs every 10 minutes (and on manual dispatch) and GETs
`/api/v1/health`, which also checks PostgreSQL connectivity. This keeps the Render free web
service from sleeping after 15 minutes idle and exercises Supabase so the project does not
pause after ~7 days of low activity.

Caveats: GitHub Actions cron can be delayed at peak times, and GitHub disables scheduled
workflows after 60 days without repository activity. Trigger `workflow_dispatch` or push a
commit to re-enable it. For stricter uptime, point an external pinger (for example
cron-job.org or UptimeRobot on a free tier) at the same health URL.

### Social preview

`docs/screenshots/social-preview.png` (1280×640) is the repository social preview image. The
GitHub API does not expose social preview uploads, so set it once from the web UI:
**Settings → Social preview → Edit → Upload an image**.

## Topology

```text
Browser
  │
  ├── Cloudflare Pages (static React build)
  │        │  VITE_API_BASE_URL → https://<api-host>/api/v1
  │        ▼
  └── Render free web service (FastAPI, Docker)
           │
           ├── Supabase PostgreSQL + pgvector (DATABASE_URL)
           ├── optional S3-compatible storage (only needed for uploads)
           └── mock LLM/embeddings (no API key) or Groq (optional)
```

The public demo needs **no worker and no object storage**: the seed task writes
documents, chunks, datasets, experiments, results, and traces directly to
PostgreSQL, and the demo account is blocked from every non-GET request.

## Local (Docker Compose)

```bash
cp .env.example .env
docker compose up -d --build
```

Services: PostgreSQL + pgvector, Redis, LocalStack (S3/SQS), FastAPI API, worker,
and the Vite frontend. The API container applies Alembic migrations before starting;
the worker polls the database-backed job queue by default. Uploaded files are written to
the configured S3-compatible bucket (LocalStack locally), and the worker stores chunk
embeddings in pgvector. The same worker also executes experiments, so it must be running
for queued experiments to progress.

### Queue backends

`QUEUE_BACKEND=database` (default) processes jobs directly from PostgreSQL.
`QUEUE_BACKEND=sqs` publishes job notifications to LocalStack SQS while PostgreSQL remains
the source of truth; the worker long-polls SQS and falls back to database polling if a
message is missing or lost. Exhausted jobs are marked failed and, in SQS mode, published to
`<SQS_QUEUE_NAME>-dlq`.

```bash
# Exercise the SQS adapter locally
QUEUE_BACKEND=sqs docker compose up -d --build
```

Rate limiting is enabled by default (`RATE_LIMIT_ENABLED=true`): authentication is limited
per client IP and query/upload/experiment/import operations per user. Limits and the window
are configurable in `.env`. The limiter is in-process; a multi-replica deployment should use
a shared store or gateway-level limiting.

### Local public demo

```bash
# Seed (idempotent). Add --reset to delete and recreate the demo account and data.
docker compose run --rm api python -m app.seed_demo
docker compose run --rm api python -m app.seed_demo --reset
```

Then open http://localhost:5173 and choose **Explore the demo**. The landing page only
shows the button when `/api/v1/demo` reports `enabled=true` and `seeded=true`.

## Provider configuration

- `EMBEDDING_PROVIDER=hash` (default) is deterministic and needs no credentials or network.
- `LLM_PROVIDER=mock` (default) returns a deterministic, context-grounded answer and needs
  no credentials.
- To use hosted generation, set `LLM_PROVIDER=groq` and provide `GROQ_API_KEY` (free tier).
  `GROQ_MODEL`, `GROQ_API_BASE`, and timeouts are configurable. Startup fails fast if the
  provider is `groq` without a key.
- Provider keys are read only from the environment and are never exposed by the API.
- The optional LLM judge is off by default (`ENABLE_LLM_JUDGE=false`) and is skipped for
  the mock provider. Dataset CSV imports are bounded by `MAX_DATASET_IMPORT_BYTES` and
  `MAX_DATASET_IMPORT_ROWS`. Experiments record the configured providers/models in an
  immutable snapshot; provider settings are not overridable per experiment.
- Experiment jobs use the same bounded retry settings as document ingestion
  (`JOB_MAX_ATTEMPTS`, `JOB_RETRY_BACKOFF_SECONDS`, `JOB_POLL_INTERVAL_SECONDS`). SQS mode
  additionally honours `SQS_QUEUE_NAME`, `SQS_ENDPOINT_URL`, `SQS_WAIT_TIME_SECONDS`, and
  `SQS_VISIBILITY_TIMEOUT_SECONDS`.
- Failure behaviour is documented in [FAILURE_MODES.md](FAILURE_MODES.md).

## Public read-only demo

`DEMO_ENABLED=true` (default) exposes two public endpoints:

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/v1/demo` | Whether the demo is enabled and seeded, plus a visitor-facing message. |
| `POST` | `/api/v1/demo/session` | Issues a short-lived token for the seeded demo user (rate-limited per IP). |

The token belongs to a real user row with `is_demo=true`. `get_current_user`
rejects every non-GET request for that user with `403`, so the demo cannot
upload documents, create datasets/experiments, delete resources, or invoke
query/evaluation providers. The frontend additionally hides or disables those
controls and displays a "Sample data" banner.

Demo-related settings:

| Variable | Default | Notes |
|---|---|---|
| `DEMO_ENABLED` | `true` | Set `false` to hide the demo entirely. |
| `DEMO_EMAIL` | `demo@example.com` | Must be unique; the seed fails if a non-demo user owns it. |
| `DEMO_TOKEN_EXPIRE_MINUTES` | `60` | Short-lived tokens limit exposure. |
| `ALLOW_REGISTRATION` | `true` | Set `false` on the public deployment so visitors cannot create accounts. |
| `SEED_DEMO_ON_STARTUP` | `false` | Convenient on single-instance free hosting; safe because the seed is idempotent. |

Recommended hosted values:

```dotenv
DEMO_ENABLED=true
DEMO_EMAIL=demo@example.com
DEMO_TOKEN_EXPIRE_MINUTES=60
ALLOW_REGISTRATION=false
SEED_DEMO_ON_STARTUP=true
LLM_PROVIDER=mock
EMBEDDING_PROVIDER=hash
QUEUE_BACKEND=database
```

## Hosted deployment (free tiers only)

The repository includes [../render.yaml](../render.yaml) for the API and
`frontend/public/_redirects` for Cloudflare Pages SPA routing. Nothing is
deployed automatically; create the accounts and providers you prefer.

### Inputs needed from the operator

| Input | Why | Secret? |
|---|---|---|
| GitHub repository URL | Render and Cloudflare deploy from Git | No |
| Supabase project + `DATABASE_URL` (psycopg form) | Hosted PostgreSQL + pgvector | **Yes** |
| Render account/workspace access | API web service | No (account access) |
| Cloudflare Pages account access | Static frontend | No (account access) |
| Final frontend origin | API `CORS_ORIGINS` | No |
| Optional custom domain | Branding/HTTPS | No |
| Recording tool (OBS/Zoom/Loom) | Demo video | No |

No LLM, embedding, S3, or SQS credentials are required for the read-only demo. If
writable accounts are enabled later, add an S3-compatible bucket, a worker host, and
optionally `GROQ_API_KEY`.

### 1. Database — Supabase (recommended free option)

1. Create a Supabase project and wait for PostgreSQL to provision.
2. In the SQL editor run: `CREATE EXTENSION IF NOT EXISTS vector;`
3. Copy the connection string and convert it to the psycopg driver:
   `postgresql+psycopg://postgres:<password>@<host>:5432/postgres`.
   Use the direct connection or the pooler URL that supports prepared
   statements; the app uses SQLAlchemy + psycopg.
4. Set it as `DATABASE_URL` on the API host. Do not commit it.

Supabase free projects pause after a period of inactivity and have storage/row
limits; confirm the current limits before relying on them. Render's free
PostgreSQL is also usable but is time-limited, so it is not the default choice
for a long-lived portfolio demo.

### 2. Backend — Render free web service

1. Push this repository to GitHub.
2. Render Dashboard → **New → Blueprint** → select the repository. Render reads
   `render.yaml` and creates `evalforge-api`.
3. Set the `sync: false` environment variables:
   - `DATABASE_URL` — the Supabase string above.
   - `CORS_ORIGINS` — the final frontend origin, e.g.
     `https://evalforge.pages.dev` (no trailing slash).
4. Deploy. The container runs `alembic upgrade head` and then uvicorn on `$PORT`.
5. Verify:
   ```bash
   curl https://<api-host>/api/v1/health
   curl https://<api-host>/api/v1/demo
   ```

The free web service sleeps after inactivity and cold-starts on the next
request. The startup seed runs once and is idempotent, but a cold start can take
longer than the first browser request; reload if necessary. Multi-instance
scaling is not supported by the in-process rate limiter or startup seed.

### 3. Frontend — Cloudflare Pages

1. Cloudflare Dashboard → **Workers & Pages → Create → Pages → Connect to Git**.
2. Build command: `npm run build`; output directory: `dist`; root directory:
   `frontend`.
3. Environment variable for the build:
   `VITE_API_BASE_URL=https://<api-host>/api/v1`.
4. Deploy. `_redirects` makes client-side routes such as `/dashboard` resolve to
   `index.html`; `_headers` adds basic browser hardening headers.
5. Update the API's `CORS_ORIGINS` to the Pages domain and redeploy the API if
   needed.

### 4. Seed the hosted demo

`SEED_DEMO_ON_STARTUP=true` seeds on the first API start. To seed explicitly from
a machine with database access:

```bash
cd backend
DATABASE_URL='postgresql+psycopg://...' \
JWT_SECRET_KEY='<existing secret>' \
python -m app.seed_demo
```

The seed creates one demo workspace/project, three indexed documents with chunks
and embeddings, a four-example dataset, two completed experiments, and query
traces. It performs real (deterministic) retrieval and mock generation, so the
displayed numbers are reproducible outputs of this codebase — not fabricated
benchmarks.

### 5. Optional object storage

Uploads are disabled for the demo and registration is closed, so no bucket is
required. If you enable writable accounts, configure an S3-compatible bucket
(`S3_ENDPOINT_URL`, `S3_BUCKET`, `AWS_REGION`, `AWS_ACCESS_KEY_ID`,
`AWS_SECRET_ACCESS_KEY`) and run a worker. The storage layer is lazy and is not
touched during read-only demo usage.

### 6. Optional worker

Queued documents and experiments need `python -m app.worker`. Render background
workers are not part of the free tier, so the public demo is deliberately
read-only. For a full writable demo, run the worker locally against the hosted
database or use a host that permits a long-running process. Do not point a
public worker at a database shared with untrusted users without reviewing
ownership and rate-limit behaviour.

## Free-tier constraints to verify

- Cold starts, request timeouts, and inactivity sleeps.
- Database pause behaviour and connection limits (especially poolers).
- Storage and row limits.
- Whether a long-running worker is permitted.
- pgvector availability and version.
- Cloudflare Pages build minutes and bandwidth.

These constraints are documented honestly and may change. No paid services are
introduced without explicit approval.

## Verification checklist

```bash
# API health and demo status
curl -sS https://<api-host>/api/v1/health
curl -sS https://<api-host>/api/v1/demo

# A demo session should be read-only
TOKEN=$(curl -sS -X POST https://<api-host>/api/v1/demo/session | jq -r .access_token)
curl -sS -H "Authorization: Bearer $TOKEN" https://<api-host>/api/v1/workspaces
curl -sS -o /dev/null -w '%{http_code}\n' -X POST \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"name":"blocked"}' https://<api-host>/api/v1/workspaces   # expect 403

# Registration should be closed
curl -sS -o /dev/null -w '%{http_code}\n' -X POST \
  -H 'Content-Type: application/json' \
  -d '{"email":"visitor@example.com","password":"password123"}' \
  https://<api-host>/api/v1/auth/register   # expect 403
```
