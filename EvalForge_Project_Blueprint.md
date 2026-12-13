
# EvalForge — Project Blueprint

> An AI evaluation and observability platform for RAG and LLM applications.
>
> **Goal:** Build a production-minded, publicly demoable portfolio project that demonstrates AI engineering, backend development, system design, testing, and deployment skills.

---

## 1. Project Overview

EvalForge helps developers evaluate, compare, and debug RAG/LLM applications.

Instead of building another chatbot, we're building the infrastructure around AI applications:

- Ingest and index knowledge documents.
- Create evaluation datasets.
- Run RAG queries against indexed documents.
- Measure retrieval and answer quality.
- Execute repeatable evaluation experiments.
- Compare experiment results.
- Inspect traces, retrieved chunks, latency, and token usage.

The project should demonstrate that its developer understands both AI application engineering and backend systems.

### Target roles

- AI Engineer
- Applied AI Engineer
- AI Backend Engineer
- Python Backend Engineer
- LLM Application Engineer
- RAG Engineer

### Portfolio requirements

The finished project must have:

1. A live, publicly accessible demonstration.
2. A public GitHub repository.
3. Seeded sample data so visitors can explore without API keys.
4. A clear architecture diagram.
5. A detailed README.
6. API and data-model documentation.
7. A short demonstration video.
8. Interview preparation notes explaining architectural decisions and trade-offs.

---

## 2. Core Principles

- No paid subscriptions or mandatory paid services.
- No hard dependency on local LLMs or Ollama.
- No hardcoded API keys or credentials.
- Use free tiers only after verifying their current limitations.
- Never assume free-tier hosting is permanently available.
- Keep the application deployable without external AI credentials through a deterministic mock provider.
- Do not fabricate performance benchmarks or evaluation results.
- Do not label simplified custom metrics as canonical RAGAS metrics.
- Prefer a modular monolith over unnecessary microservices.
- Build incrementally and test every milestone.
- No Kubernetes.
- No unnecessary infrastructure complexity.

---

## 3. Technology Stack

### Frontend

| Technology | Purpose |
|---|---|
| React | UI |
| TypeScript | Type safety |
| Vite | Development and build tooling |
| Tailwind CSS | Styling |
| React Router | Navigation |
| TanStack Query | Server state management |
| Recharts | Metrics and experiment visualisation |

Deployment target: Cloudflare Pages free static hosting, subject to current plan limits.

### Backend

| Technology | Purpose |
|---|---|
| Python | Primary language |
| FastAPI | REST API |
| Pydantic | Validation and schemas |
| SQLAlchemy | ORM |
| Alembic | Database migrations |
| Pytest | Testing |
| HTTPX | API and integration testing |

Architecture: modular monolith with a separately executable worker process.

### Database and infrastructure

| Technology | Purpose |
|---|---|
| PostgreSQL | Primary database |
| pgvector | Vector similarity search |
| Redis | Optional caching or local queue experimentation |
| Docker Compose | Local development environment |
| LocalStack | Local AWS-compatible S3/SQS emulation |

### AI integration

Use provider abstractions rather than coupling the application to one vendor.

Initial implementation:

- One real hosted LLM provider, subject to verified free-tier availability.
- One deterministic mock provider.
- An embedding-provider abstraction.
- An optional hosted embedding implementation.
- A lightweight CPU-compatible fallback only if practical.

Never make the application depend on a local large language model.

### Deployment

Possible free-tier deployment arrangement:

- Frontend: Cloudflare Pages.
- Backend: Render free web service, if current availability and limits are suitable.
- Database: Supabase free PostgreSQL, if current limits and inactivity policies are suitable.
- Background execution: database-backed job queue and worker strategy.

Free hosting may introduce cold starts, storage limits, inactivity pauses, and execution restrictions. Document these limitations honestly.

Do not introduce paid services without explicit approval.

---

## 4. High-Level Architecture

```text
                     ┌──────────────────────┐
                     │     React Frontend   │
                     │   TypeScript + Vite  │
                     └──────────┬───────────┘
                                │
                                │ HTTPS / REST
                                ▼
                     ┌──────────────────────┐
                     │      FastAPI         │
                     │    Modular Backend   │
                     └──────────┬───────────┘
                                │
              ┌─────────────────┼─────────────────┐
              │                 │                 │
              ▼                 ▼                 ▼
       ┌────────────┐    ┌─────────────┐   ┌──────────────┐
       │ PostgreSQL │    │ Object      │   │ AI Provider  │
       │ + pgvector │    │ Storage     │   │ Abstraction  │
       └────────────┘    └─────────────┘   └──────────────┘
              │
              ▼
       ┌──────────────┐
       │ Job Queue    │
       │ PostgreSQL   │
       └──────┬───────┘
              │
              ▼
       ┌──────────────┐
       │ Background   │
       │ Worker       │
       └──────────────┘
```

### Local infrastructure

Docker Compose should provide:

- PostgreSQL with pgvector.
- Redis, if needed.
- LocalStack for S3/SQS integration.
- Backend API.
- Optional worker service.
- Frontend development server.

The hosted deployment should not require LocalStack.

---

## 5. Product Modules

### Module A — Workspaces and Projects

Users should be able to:

- Create an account.
- Create workspaces.
- Create projects inside workspaces.
- View project details.
- Manage project settings.
- Access only resources they own or are authorised to access.

Security requirement: enforce ownership and authorisation at the backend, not merely in the frontend.

### Module B — Knowledge Base Management

Users should be able to:

- Upload PDF and TXT documents.
- View uploaded documents.
- Inspect document-processing status.
- Delete documents.
- Inspect extracted text and chunks.
- View indexing errors.

Processing pipeline:

```text
Upload
  |
  v
Validate file
  |
  v
Store original file
  |
  v
Extract text
  |
  v
Clean text
  |
  v
Split into chunks
  |
  v
Generate embeddings
  |
  v
Persist chunks and vectors
  |
  v
Mark document indexed
```

Initial supported formats:

- PDF
- TXT

Do not add DOCX or other formats until the basic pipeline is reliable.

### Module C — Evaluation Datasets

Users should be able to create datasets containing evaluation examples.

Each example should support:

- Question.
- Expected answer.
- Optional reference context.
- Optional metadata.

CSV import should include:

- Header validation.
- Required-column validation.
- Invalid-row reporting.
- Duplicate handling.
- Clear import results.

Dataset examples should be reusable across experiments.

### Module D — RAG Query Pipeline

The application should:

1. Accept a user question.
2. Generate a query embedding.
3. Retrieve relevant document chunks.
4. Build a context-aware prompt.
5. Invoke the configured LLM provider.
6. Return the answer.
7. Record retrieved chunks and execution metadata.

A query response should expose:

- Generated answer.
- Retrieved chunks.
- Similarity scores.
- Provider and model.
- Latency.
- Token usage, when available.
- Relevant trace identifier.

### Module E — Evaluation Metrics

Implement transparent evaluation metrics.

Initial metrics:

| Metric | Purpose |
|---|---|
| Context Precision | Measures relevance of retrieved context |
| Context Recall | Measures coverage of reference information |
| Answer Similarity | Measures semantic similarity to an expected answer |
| Faithfulness | Evaluates whether the answer is supported by retrieved context |
| Answer Relevancy | Evaluates whether the answer addresses the question |

Important distinctions:

- Implemented custom heuristic metrics must be labelled as custom approximations.
- Semantic similarity is not equivalent to factual correctness.
- Faithfulness and answer relevancy should use an evaluator where appropriate.
- An LLM judge is not ground truth.
- Record evaluator model, prompt version, and evaluation configuration.

RAGAS may be integrated if the selected version and metric interfaces are verified and correctly implemented.

Do not claim RAGAS compatibility for custom implementations.

### Module F — Experiment Runner

An experiment runs a dataset through a configured RAG pipeline and evaluates each result.

An experiment should contain:

- Dataset reference.
- Project reference.
- Configuration snapshot.
- Retrieval settings.
- Provider and model configuration.
- Evaluation configuration.
- Execution status.
- Start and completion timestamps.
- Per-example results.
- Aggregate metrics.

Experiment configurations must be immutable snapshots once execution begins.

This ensures that historical results remain interpretable even when project settings change.

### Module G — Experiment Comparison

Allow users to compare two completed experiments.

Display:

- Aggregate metric differences.
- Per-example score differences.
- Latency differences.
- Retrieval differences.
- Failure counts.
- Configuration differences.

Do not imply that a score improvement proves overall model superiority.

### Module H — Trace Explorer

Each query and experiment example should produce an inspectable trace.

Trace details should include:

- Request identifier.
- Execution status.
- Provider and model.
- Retrieval duration.
- Generation duration.
- Total latency.
- Retrieved chunks.
- Token usage, when available.
- Retry count.
- Sanitised error details.

Never expose API keys, credentials, or sensitive provider responses in logs.

---

## 6. Public Demo Mode

A public demo is mandatory.

Visitors should be able to explore the application without registering or supplying API keys.

Seed the demo with:

- Example workspace.
- Example project.
- Sample knowledge documents.
- Sample evaluation dataset.
- Completed experiments.
- Example traces.
- Sample comparison results.

The UI must clearly label seeded data as sample data.

### Demo restrictions

Anonymous visitors should not be able to:

- Submit unrestricted AI requests.
- Upload arbitrary documents.
- Launch expensive experiments.
- Modify shared demo data.
- Access private user resources.

Provide read-only access to seeded records.

The demo must remain useful even if all external AI providers are unavailable.

---

## 7. Database Design

Initial entities:

```text
users
  |
  └── workspaces
        |
        └── projects
              |
              ├── documents
              │     |
              │     └── document_chunks
              |
              ├── datasets
              │     |
              │     └── dataset_examples
              |
              ├── experiments
              │     |
              │     └── experiment_results
              |
              └── traces
```

Additional entities may include:

- API credentials metadata.
- Job records.
- Provider configurations.
- Evaluation configurations.
- Audit events.

### Important database requirements

- UUID primary keys.
- Foreign-key constraints.
- Appropriate indexes.
- Timestamps.
- Explicit ownership relationships.
- Migration-managed schema changes.
- Vector index for embeddings.
- JSONB for suitable configuration snapshots and metadata.

Avoid using JSONB as a replacement for relational modelling.

---

## 8. Background Job Architecture

The application needs asynchronous document ingestion and experiment execution.

Use a queue abstraction:

```python
class JobQueue:
    def enqueue(self, job):
        raise NotImplementedError

    def acknowledge(self, job_id):
        raise NotImplementedError

    def reject(self, job_id, error):
        raise NotImplementedError
```

Initial adapters:

```text
DatabaseJobQueue
    PostgreSQL-backed jobs for hosted deployment.

SqsJobQueue
    LocalStack SQS for local integration testing.
```

Both adapters should use the same job-processing business logic.

### Job reliability requirements

- Idempotent processing.
- Bounded retries.
- Retry backoff.
- Explicit job status.
- Failure recording.
- Dead-letter handling.
- Duplicate-job protection.
- Safe worker shutdown.

Do not claim exactly-once execution. Design for at-least-once delivery with idempotent handlers.

The PostgreSQL-backed queue is the initial deployment strategy because a free hosting environment may not support a permanently running worker.

Verify the actual hosting constraints before finalising deployment architecture.

---

## 9. API Structure

Use versioned REST endpoints.

Initial proposed routes:

```text
/api/v1/health

/api/v1/auth/register
/api/v1/auth/login
/api/v1/auth/me

/api/v1/workspaces
/api/v1/workspaces/{workspace_id}

/api/v1/projects
/api/v1/projects/{project_id}

/api/v1/projects/{project_id}/documents
/api/v1/documents/{document_id}

/api/v1/projects/{project_id}/datasets
/api/v1/datasets/{dataset_id}/examples
/api/v1/datasets/{dataset_id}/import

/api/v1/projects/{project_id}/query

/api/v1/projects/{project_id}/experiments
/api/v1/experiments/{experiment_id}
/api/v1/experiments/{experiment_id}/results
/api/v1/experiments/compare

/api/v1/traces
/api/v1/traces/{trace_id}

/api/v1/demo
```

These are proposed endpoints, not a requirement to implement every route in the first milestone.

Keep request and response schemas explicit.

Use appropriate HTTP status codes and consistent error responses.

---

## 10. Frontend Pages

Initial UI structure:

```text
Landing Page
  |
  ├── Login / Registration
  |
  ├── Dashboard
  │     |
  │     ├── Workspace Overview
  │     └── Project List
  |
  ├── Project Overview
  │     |
  │     ├── Knowledge Base
  │     ├── Datasets
  │     ├── Query Playground
  │     ├── Experiments
  │     ├── Comparisons
  │     └── Traces
  |
  └── Public Demo
```

### Dashboard

Show:

- Projects.
- Documents indexed.
- Available datasets.
- Recent experiments.
- Recent evaluation metrics.

### Knowledge Base

Show:

- Document list.
- Upload status.
- Processing status.
- Chunk count.
- Processing errors.

### Dataset Manager

Show:

- Dataset list.
- Example count.
- CSV import.
- Example editor.

### Experiment Creation

Allow selection of:

- Dataset.
- Retrieval configuration.
- Provider/model.
- Evaluation metrics.

Display a clear configuration summary before execution.

### Experiment Details

Show:

- Status.
- Aggregate metrics.
- Per-example results.
- Execution duration.
- Trace links.

### Comparison View

Show two experiments side by side, with metric deltas and configuration differences.

### Trace Details

Show an inspectable execution timeline, retrieved chunks, provider metadata, and sanitised errors.

---

## 11. Security and Reliability

Security is part of the project, not a final cosmetic task.

Requirements:

- Password hashing using a suitable password-hashing algorithm.
- Secure authentication implementation.
- Backend ownership checks.
- Input validation.
- File type and size validation.
- Upload filename sanitisation.
- Secrets stored in environment variables.
- No secrets committed to Git.
- Rate limits where appropriate.
- Safe error messages.
- Sanitised logs.
- Public demo isolation.
- Database constraints.
- Transaction boundaries.
- Idempotent job handlers.

Document security limitations honestly.

Do not describe the project as production-secure without appropriate testing and review.

---

## 12. Testing Strategy

### Backend unit tests

Test:

- Chunking.
- Text extraction.
- Retrieval.
- Prompt construction.
- Evaluation metrics.
- Provider adapters.
- Job handlers.
- Configuration validation.

### Integration tests

Test:

- Database operations.
- Migrations.
- Document ingestion.
- Vector persistence.
- Retrieval.
- Queue behaviour.
- Experiment persistence.

### API tests

Test:

- Authentication.
- Authorisation.
- Validation errors.
- Missing resources.
- Invalid requests.
- Public demo restrictions.

### Frontend tests

Test critical user flows and important components.

### End-to-end tests

At minimum:

1. Open public demo.
2. View a sample project.
3. Inspect documents.
4. Open a dataset.
5. Inspect a completed experiment.
6. Compare two experiments.
7. Inspect a trace.

### CI

GitHub Actions should run:

- Backend linting.
- Backend formatting checks.
- Backend tests.
- Frontend linting.
- Frontend build.
- Type checking.

---

## 13. Repository Structure

Proposed structure:

```text
evalforge/
│
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   └── v1/
│   │   ├── core/
│   │   ├── db/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   ├── repositories/
│   │   ├── providers/
│   │   ├── retrieval/
│   │   ├── evaluation/
│   │   ├── jobs/
│   │   └── main.py
│   │
│   ├── migrations/
│   ├── tests/
│   └── pyproject.toml
│
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── features/
│   │   ├── hooks/
│   │   ├── services/
│   │   ├── types/
│   │   └── App.tsx
│   │
│   └── package.json
│
├── infrastructure/
│   ├── docker/
│   └── localstack/
│
├── docs/
│   ├── ARCHITECTURE.md
│   ├── API.md
│   ├── DATA_MODEL.md
│   ├── EVALUATION.md
│   ├── DEPLOYMENT.md
│   ├── SECURITY.md
│   ├── IMPLEMENTATION_STATUS.md
│   └── adr/
│
├── scripts/
│
├── docker-compose.yml
├── .env.example
├── .gitignore
└── README.md
```

Adjust this structure when justified by implementation needs. Avoid unnecessary abstraction.

---

## 14. Implementation Milestones

Build in controlled milestones. Each milestone must be tested and reviewed before moving forward.

### M0 — Foundation

Scope:

- Inspect the existing repository.
- Initialise frontend and backend.
- Configure Docker Compose.
- Start PostgreSQL with pgvector.
- Add Redis only if justified.
- Configure LocalStack.
- Add backend health endpoint.
- Add configuration validation.
- Add linting and formatting.
- Add frontend type checking.
- Add basic GitHub Actions CI.
- Create initial documentation.
- Create `.env.example`.

Acceptance criteria:

- Frontend starts.
- Backend starts.
- Database starts.
- Database connection works.
- pgvector extension is available.
- Health endpoint works.
- Configuration validation catches missing required values.
- CI checks execute successfully.
- README has verified setup instructions.

**Stop after M0. Report results and wait for approval.**

### M1 — Database and Identity

Scope:

- SQLAlchemy models.
- Alembic migrations.
- Users.
- Workspaces.
- Projects.
- Authentication.
- Password hashing.
- Ownership and authorisation.
- Project CRUD.
- Initial dashboard UI.

Acceptance criteria:

- Migrations apply successfully.
- Users can register and authenticate.
- Users can create workspaces and projects.
- Users cannot access another user's private projects.
- API tests cover ownership boundaries.

### M2 — Document Ingestion

Scope:

- Object storage abstraction.
- LocalStack S3 integration.
- PDF/TXT validation.
- Text extraction.
- Chunking.
- Database-backed job queue.
- Worker process.
- Document and chunk persistence.

Acceptance criteria:

- A document can be uploaded.
- Invalid files are rejected.
- Valid files are stored.
- Text is extracted.
- Chunks are persisted.
- Processing status is updated.
- Failed jobs are recorded.
- Duplicate processing is handled safely.

### M3 — Retrieval and RAG

Scope:

- Embedding abstraction.
- Embedding provider.
- pgvector storage.
- Similarity search.
- Retrieval configuration.
- Prompt construction.
- Real LLM provider.
- Deterministic mock provider.
- Query endpoint.

Acceptance criteria:

- Documents can be embedded.
- Relevant chunks can be retrieved.
- A query can use retrieved context.
- Responses include source chunks.
- Provider errors are handled.
- Mock mode works without API credentials.
- Tests verify retrieval behaviour.

### M4 — Datasets and Evaluation

Scope:

- Dataset CRUD.
- Dataset examples.
- CSV import.
- Evaluation metrics.
- Evaluator abstraction.
- Optional LLM-as-a-Judge.

Acceptance criteria:

- Datasets can be created.
- CSV import validates rows.
- Invalid rows are reported.
- Evaluation metrics produce documented outputs.
- Metric limitations are documented.
- Evaluator model and prompt version are recorded.

### M5 — Experiments and Jobs

Scope:

- Experiment creation.
- Immutable configuration snapshots.
- Asynchronous execution.
- Per-example result persistence.
- Aggregate metrics.
- Retry handling.
- Failure handling.

Acceptance criteria:

- An experiment can run against a dataset.
- Results are persisted.
- Experiment status updates correctly.
- Configuration snapshots do not change.
- Failed jobs can be inspected.
- Duplicate job delivery does not corrupt results.

### M6 — Dashboard and Observability

Scope:

- Project dashboard.
- Experiment history.
- Metric visualisation.
- Experiment comparison.
- Trace explorer.
- Execution timeline.
- Error inspection.

Acceptance criteria:

- Historical experiments are visible.
- Two experiments can be compared.
- Metric deltas are accurate.
- Traces can be inspected.
- Sensitive information is not exposed.

### M7 — Hardening

Scope:

- SQS/LocalStack queue adapter.
- Queue integration tests.
- Security review.
- Failure-path testing.
- Rate limiting where appropriate.
- Logging improvements.
- Documentation improvements.

Acceptance criteria:

- Both queue adapters use the same job-processing logic.
- Retry and dead-letter behaviour is tested.
- Ownership checks cover all relevant resources.
- Failure cases are documented.
- No secrets are committed.

### M8 — Deployment and Portfolio

Scope:

- Deploy frontend.
- Deploy backend.
- Configure hosted database.
- Configure storage strategy.
- Seed demo data.
- Enable public read-only demo.
- Add architecture diagram.
- Complete README.
- Record demo video.
- Prepare interview notes.
- Write accurate resume bullets.

Acceptance criteria:

- Public application loads.
- Backend health endpoint works.
- Demo data is accessible.
- Visitors need no API keys.
- Demo cannot trigger unrestricted expensive jobs.
- Setup and deployment documentation is accurate.
- All resume claims are supported by implemented functionality.

---

## 15. Documentation Deliverables

### README.md

Must include:

- Project overview.
- Screenshots.
- Live demo link, once verified.
- Architecture diagram.
- Features.
- Technology stack.
- Local setup.
- Environment variables.
- Testing instructions.
- API documentation link.
- Known limitations.
- Future improvements.

### ARCHITECTURE.md

Explain:

- Modular monolith structure.
- Request lifecycle.
- Document ingestion pipeline.
- Retrieval pipeline.
- Experiment execution.
- Job queue design.
- Storage abstraction.
- Deployment topology.

### EVALUATION.md

Explain:

- Metric definitions.
- Metric implementation.
- Metric limitations.
- LLM judge design.
- Prompt versioning.
- Reproducibility.
- Evaluation configuration.

### DATA_MODEL.md

Explain:

- Database entities.
- Relationships.
- Indexes.
- Ownership boundaries.
- Vector storage.

### DEPLOYMENT.md

Explain:

- Local environment.
- Hosted environment.
- Free-tier constraints.
- Environment configuration.
- Cold-start limitations.
- Database and storage limitations.

### SECURITY.md

Explain:

- Authentication.
- Authorisation.
- File validation.
- Secrets handling.
- Demo isolation.
- Logging practices.
- Known security limitations.

### IMPLEMENTATION_STATUS.md

Maintain:

- Current milestone.
- Completed tasks.
- Pending tasks.
- Test results.
- Known issues.
- Decisions.
- Next steps.

---

## 16. Coding Agent Instructions

The coding agent must follow these instructions throughout the project.

### Before implementation

1. Read this complete blueprint.
2. Inspect the existing repository.
3. Inspect the current environment.
4. Identify existing code and configuration.
5. Identify potential conflicts.
6. Present a concise implementation plan.
7. List the exact commands it intends to run.
8. Identify any assumptions.

Do not immediately generate the entire application.

### Implementation rules

- Implement only the currently approved milestone.
- Do not silently change the architecture.
- Do not add paid dependencies or services.
- Do not introduce unnecessary frameworks.
- Do not invent API keys, URLs, or credentials.
- Do not commit secrets.
- Do not fabricate test results.
- Do not claim a feature works without testing it.
- Do not remove existing user work without permission.
- Keep code modular and understandable.
- Add tests alongside functionality.
- Update documentation when behaviour changes.
- Record meaningful architectural decisions as ADRs.

### After every milestone

Report:

1. What was implemented.
2. Files created or modified.
3. Commands executed.
4. Tests executed.
5. Actual test results.
6. Known issues.
7. Deviations from the blueprint.
8. Remaining work.
9. Recommended next milestone.

Update `docs/IMPLEMENTATION_STATUS.md`.

Then stop and wait for explicit approval.

### Initial task

**Implement M0 only.**

Do not start M1 until M0 has been reviewed and approved.

---

## 17. Timeline

Indicative estimate: 5–7 weeks of consistent development.

| Milestone | Estimated duration |
|---|---:|
| M0 — Foundation | 2–3 days |
| M1 — Identity and database | 3–5 days |
| M2 — Document ingestion | 4–5 days |
| M3 — RAG pipeline | 4–6 days |
| M4 — Evaluation | 4–5 days |
| M5 — Experiments | 4–5 days |
| M6 — Dashboard and traces | 4–6 days |
| M7 — Hardening | 3–4 days |
| M8 — Deployment and portfolio | 3–5 days |

These are planning estimates, not guaranteed completion dates. Debugging, integration issues, and free-tier restrictions may extend the schedule.

---

## 18. Definition of Done

EvalForge is considered portfolio-ready only when:

- [ ] Frontend and backend are deployed.
- [ ] Public demo is accessible.
- [ ] Seeded sample data is available.
- [ ] Document ingestion works.
- [ ] Vector retrieval works.
- [ ] RAG query execution works.
- [ ] Evaluation metrics work and are documented.
- [ ] Experiments execute asynchronously.
- [ ] Experiment results persist.
- [ ] Experiments can be compared.
- [ ] Traces can be inspected.
- [ ] Authentication and ownership checks work.
- [ ] Tests cover critical functionality.
- [ ] CI passes.
- [ ] Architecture documentation is complete.
- [ ] README is complete.
- [ ] Demo video is recorded.
- [ ] Resume claims match the actual implementation.

---

## 19. Final Product Positioning

**EvalForge — Evaluation and Observability for RAG Applications**

A developer platform for building, evaluating, comparing, and debugging retrieval-augmented generation systems.

The project should demonstrate practical understanding of:

- Python backend engineering.
- REST API design.
- PostgreSQL and pgvector.
- Asynchronous processing.
- Queue reliability.
- RAG architecture.
- Embeddings and vector retrieval.
- LLM provider abstraction.
- LLM evaluation.
- Experiment reproducibility.
- Observability.
- Authentication and authorisation.
- Docker-based development.
- Automated testing.
- Deployment constraints.

The objective is not to maximise the number of technologies used.

The objective is to build a working system, understand every important architectural decision, and be able to defend those decisions in a technical interview.
