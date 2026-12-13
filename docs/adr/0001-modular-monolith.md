# ADR 0001: Modular monolith with a separate worker

- **Status:** Accepted
- **Date:** 2026-12-09

## Context

EvalForge needs document ingestion and experiment execution that are too slow for request
handlers, while keeping the system understandable and cheap to host on free tiers.

## Decision

Build a single FastAPI application organised by domain module, plus a separately
executable worker process that shares the same codebase and business logic. Use a
database-backed job queue by default, with an SQS adapter for local integration testing.

## Consequences

- Simple local development and deployment; one codebase, one dependency set.
- No microservice network boundaries or distributed transactions.
- The worker must be deployable where a long-running process is permitted; otherwise a
  scheduled trigger processes jobs in bounded batches.
- Job handlers must be idempotent because delivery is at-least-once.
