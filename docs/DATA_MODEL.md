# Data Model

> Status: **M8 implemented** (`users` with `is_demo`, `workspaces`, `projects`,
> `documents`, `document_chunks`, `jobs`, `datasets`, `dataset_examples`,
> `experiments`, `experiment_results`, `traces`, `trace_events`). M8 adds the
> `users.is_demo` flag and no other schema changes.

## Entity hierarchy

```text
users (is_demo)
  └── workspaces
        └── projects
              ├── documents
              │     └── document_chunks
              ├── datasets
              │     └── dataset_examples
              ├── experiments
              │     └── experiment_results
              └── traces
```

## Implemented (M1)

- `users` — UUID id, unique normalised email, Argon2 password hash, optional full name,
  active flag, timestamps. M8 adds `is_demo` (boolean, default `false`), which marks the
  seeded public-demo account. The demo password is randomly generated and never exposed.
- `workspaces` — UUID id, name, `owner_id → users.id` (cascade), timestamps.
- `projects` — UUID id, `workspace_id → workspaces.id` (cascade), name, optional
  description, timestamps.

Foreign keys are indexed. A user owns workspaces; deleting a user cascades to workspaces,
and deleting a workspace cascades to its projects.

## Implemented (M2)

- `documents` — UUID id, `project_id → projects.id` (cascade), original filename,
  content type, size, storage key, status (`pending`/`processing`/`indexed`/`failed`),
  optional error, chunk count, timestamps. Deleting a project cascades to documents.
- `document_chunks` — UUID id, `document_id → documents.id` (cascade), sequential
  `chunk_index`, text content, character count, a nullable `vector(256)` embedding, and
  timestamps. Unique `(document_id, chunk_index)`. An HNSW index
  (`vector_cosine_ops`) supports approximate nearest-neighbour search. The worker stores an
  embedding for every chunk it indexes.
- `jobs` — UUID id, job type, status (`queued`/`running`/`succeeded`/`failed`), JSONB
  payload, unique idempotency key, attempt counter and limit, availability timestamp,
  lock/finish timestamps, optional error. Indexed on `(status, available_at)` for
  database-backed queue polling. `failed` is the terminal dead-letter state; SQS mode also
  publishes exhausted jobs to a separate dead-letter queue.

## Implemented (M3)

- `document_chunks.embedding` (`vector(256)`) plus `ix_document_chunks_embedding_hnsw`
  (HNSW, cosine distance). Migration `2ea27582d528` creates the pgvector extension if
  needed. The embedding width is fixed in the schema; changing the embedding provider to
  one with a different dimensionality requires a migration.
- Query answers are computed on demand from the top matching chunks; persisted query traces
  are added in M6.

## Implemented (M4)

- `datasets` — UUID id, `project_id → projects.id` (cascade), name, optional description,
  timestamps. Dataset names are unique per project (`uq_datasets_project_name`). Deleting a
  project cascades to datasets.
- `dataset_examples` — UUID id, `dataset_id → datasets.id` (cascade), question, expected
  answer, optional reference context, a JSONB `metadata` object (not null, default `{}`),
  timestamps. Deleting a dataset cascades to examples.
- Migration `5a8b57dc1c03` adds both tables and their foreign-key indexes.

## Implemented (M5)

- `experiments` — UUID id, `project_id → projects.id` (cascade),
  `dataset_id → datasets.id` (`RESTRICT`), nullable `job_id → jobs.id` (`SET NULL`),
  optional name, status (`queued`/`running`/`succeeded`/`failed`), immutable JSONB `config`
  snapshot, nullable JSONB `aggregate_metrics`, example/succeeded/failed counts, optional
  error, start/finish timestamps, timestamps. Indexed on `(project_id, created_at)` and
  status. Deleting a project cascades experiments; a dataset referenced by an experiment
  cannot be deleted.
- `experiment_results` — UUID id, `experiment_id → experiments.id` (cascade), nullable
  `dataset_example_id → dataset_examples.id` (`SET NULL`), zero-based `position`, status,
  snapshotted question/expected answer/reference context/JSONB metadata, generated answer,
  provider/model, JSONB usage, retrieval/generation/latency milliseconds, JSONB retrieved
  chunks and per-metric results, optional sanitised error, timestamps. Unique
  `(experiment_id, position)` and indexed on `(experiment_id, status)`. Result rows keep
  the example text even if the source example is edited or deleted.
- Migration `54eb2ffa6d12` adds both tables and their indexes.
- The `config` snapshot is written at creation and never updated. It records dataset
  metadata, retrieval settings, embedding/LLM providers and models, selected metrics,
  judge setting, and metric versions. Per-result rows also record the evaluator model and
  metric/prompt versions actually used.

## Implemented (M6)

- `traces` — UUID id, `project_id → projects.id` (cascade), nullable
  `experiment_id → experiments.id` (cascade) and `experiment_result_id →
  experiment_results.id` (cascade), kind (`query`/`experiment_example`), status
  (`succeeded`/`failed`), question/answer, provider/model/usage, retrieval/generation/latency
  milliseconds, retry count, JSONB retrieved chunks, optional sanitised error, and
  timestamps.
- `trace_events` — UUID id, `trace_id → traces.id` (cascade), sequence, name, status,
  duration, and JSONB detail. Unique `(trace_id, sequence)`; events are ordered by sequence.
- Migration `7c1f9a2b3d40` adds both tables and their indexes.

Additional planned entities:

- API credential metadata (never raw secrets).
- Persisted provider configurations (currently environment-only).
- Audit events.

## Conventions

- UUID primary keys.
- Explicit foreign-key constraints and ownership columns.
- Created/updated timestamps on mutable rows.
- Indexes on foreign keys and common filters.
- Alembic-managed migrations only.
- JSONB for configuration snapshots and metadata, not as a substitute for relational
  modelling.
- `vector` columns for embeddings with an appropriate index (e.g. HNSW/IVFFlat).

## Ownership boundaries

Every project-scoped resource resolves through `project → workspace → user`. Authorisation
is enforced in the backend service/repository layer. Public demo data is read-only and
isolated from private user resources.
