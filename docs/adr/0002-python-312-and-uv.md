# ADR 0002: Pin Python 3.12 and manage dependencies with uv

- **Status:** Accepted
- **Date:** 2026-12-09

## Context

The development host only provides Python 3.14.4, which is newer than the versions most of
this stack's dependencies are tested against. Backend reproducibility matters for CI and
hosted deployment.

## Decision

Pin the backend to Python 3.12 (`>=3.12,<3.13`), run it in a `python:3.12` container, and
manage dependencies with `uv` and a committed `uv.lock`.

## Consequences

- Host Python version is irrelevant to backend runtime correctness.
- Deterministic, fast dependency resolution locally and in CI.
- Must not run the backend with the host's Python 3.14.
