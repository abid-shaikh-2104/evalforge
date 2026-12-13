"""Seed the public read-only demo dataset.

The seed is intentionally idempotent: it does nothing when the demo user already
exists. ``--reset`` deletes and recreates the demo user, which cascades to all
seeded workspaces, documents, datasets, experiments, results, and traces.

Run locally with::

    python -m app.seed_demo
    python -m app.seed_demo --reset
"""

from __future__ import annotations

import argparse
import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.security import hash_password
from app.db.session import get_session_factory
from app.evaluation.metrics import METRIC_NAMES
from app.models import (
    DOCUMENT_STATUS_INDEXED,
    JOB_STATUS_SUCCEEDED,
    TRACE_KIND_QUERY,
    TRACE_STATUS_SUCCEEDED,
    Dataset,
    DatasetExample,
    Document,
    DocumentChunk,
    Job,
    Project,
    User,
    Workspace,
)
from app.providers import get_embedding_provider, get_llm_provider
from app.providers.base import EmbeddingProvider
from app.services import documents as document_service
from app.services import experiments, query, traces
from app.services.traces import TraceEventInput

logger = logging.getLogger(__name__)

DEMO_WORKSPACE_NAME = "EvalForge Demo"
DEMO_PROJECT_NAME = "Support Copilot"
DEMO_PROJECT_DESCRIPTION = (
    "A seeded RAG workspace for a fictional customer-support assistant. "
    "All data is sample data for the public read-only demo."
)
DEMO_DATASET_NAME = "Support QA"

DEMO_DOCUMENTS: list[dict[str, str]] = [
    {
        "filename": "support-handbook.txt",
        "content": (
            "Northwind Support Handbook\n"
            "Response targets\n"
            "Urgent tickets, including production outages and security incidents, receive a "
            "first response within one hour. High-priority tickets receive a first response "
            "within four business hours. Standard tickets receive a first response within one "
            "business day. The support team operates from 08:00 to 20:00 UTC, Monday to Friday. "
            "On-call coverage handles urgent tickets outside those hours.\n\n"
            "Escalation\n"
            "Escalate a ticket to the on-call engineer when a customer reports a production "
            "outage, suspected data loss, or a security incident. Include the workspace id, the "
            "affected project, the first observed timestamp, and any error codes. Do not wait "
            "for a full reproduction before escalating an outage.\n\n"
            "Refunds\n"
            "Customers may request a refund within 30 days of purchase. Refunds are approved "
            "when the request is made inside the window and the account has no outstanding "
            "policy violations. Approved refunds are returned to the original payment method "
            "within five to ten business days.\n\n"
            "Data retention\n"
            "After an account is closed, customer data is retained for 30 days to support "
            "recovery and audit requests. After the retention window, documents, chunks, "
            "datasets, experiments, and traces are permanently deleted. Customers can request "
            "earlier deletion by contacting privacy@northwind.example."
        ),
    },
    {
        "filename": "evalforge-overview.txt",
        "content": (
            "EvalForge Overview\n"
            "EvalForge is an evaluation and observability platform for retrieval-augmented "
            "generation systems. Teams ingest knowledge documents, build evaluation datasets, "
            "run repeatable experiments, compare metric deltas, and inspect traces.\n\n"
            "Retrieval\n"
            "Documents are cleaned, split into overlapping chunks, and embedded. Queries are "
            "embedded with the same provider and ranked by cosine similarity. The top matching "
            "chunks are inserted into a grounded prompt, and the answer provider must rely on "
            "the supplied context rather than outside knowledge.\n\n"
            "Experiments and metrics\n"
            "An experiment snapshots the dataset, retrieval top-k, provider models, selected "
            "metrics, and judge configuration. Each example records its generated answer, "
            "retrieved chunks, timings, and per-metric scores. Aggregate metrics report mean, "
            "minimum, maximum, and count over successful examples. Failed examples are kept for "
            "inspection and excluded from aggregates.\n\n"
            "Traces\n"
            "Every query and experiment example writes a trace with ordered retrieval and "
            "generation events, latency, provider usage, retrieved chunks, and sanitised errors. "
            "Traces make it possible to debug why an answer was produced without re-running the "
            "pipeline."
        ),
    },
    {
        "filename": "refund-policy-faq.txt",
        "content": (
            "Refund and Billing FAQ\n"
            "Can a refund be requested after 45 days? No. The standard refund window is 30 days "
            "from the date of purchase. Requests outside the window are reviewed case by case by "
            "the billing team, but approval is not guaranteed.\n\n"
            "Which payment methods are refundable? Card payments and bank transfers are "
            "refundable to the original payment method. Store credit is returned as store "
            "credit.\n\n"
            "How long does a refund take? Approved refunds are issued within two business days, "
            "and the funds usually appear on the customer's statement within five to ten business "
            "days depending on the payment provider.\n\n"
            "What happens to data after a refund? A refund does not automatically close the "
            "account. If the customer also closes the account, the standard 30-day data retention "
            "policy applies before records are permanently deleted."
        ),
    },
]

DEMO_EXAMPLES: list[dict[str, str]] = [
    {
        "question": "What is the first-response target for urgent support tickets?",
        "expected_answer": "Urgent tickets receive a first response within one hour.",
        "reference_context": "Urgent tickets receive a first response within one hour.",
    },
    {
        "question": "When should a ticket be escalated to the on-call engineer?",
        "expected_answer": (
            "Escalate production outages, suspected data loss, and security incidents to the "
            "on-call engineer without waiting for a full reproduction."
        ),
        "reference_context": (
            "Escalation is required for outages, data loss, and security incidents."
        ),
    },
    {
        "question": "How long do customers have to request a refund?",
        "expected_answer": "Customers may request a refund within 30 days of purchase.",
        "reference_context": "The standard refund window is 30 days from the date of purchase.",
    },
    {
        "question": "How long is customer data retained after account closure?",
        "expected_answer": (
            "Data is retained for 30 days after account closure, then permanently deleted."
        ),
        "reference_context": "Customer data is retained for 30 days after account closure.",
    },
]

DEMO_QUERIES = [
    "What should I include when escalating a production outage?",
    "How are experiment aggregate metrics calculated?",
    "Which refunds are returned as store credit?",
]


def _create_document(
    db: Session,
    *,
    project: Project,
    filename: str,
    content: str,
    embeddings: EmbeddingProvider,
) -> Document:
    settings = get_settings()
    cleaned = document_service.clean_text(content)
    chunks = document_service.chunk_text(
        cleaned,
        size=settings.chunk_size,
        overlap=settings.chunk_overlap,
    )
    vectors = embeddings.embed(chunks)

    document = Document(
        project_id=project.id,
        filename=filename,
        content_type="text/plain",
        size_bytes=len(cleaned.encode("utf-8")),
        storage_key=f"demo/{project.id}/{filename}",
        status=DOCUMENT_STATUS_INDEXED,
        chunk_count=len(chunks),
    )
    db.add(document)
    db.flush()

    for index, (chunk, vector) in enumerate(zip(chunks, vectors, strict=True)):
        db.add(
            DocumentChunk(
                document_id=document.id,
                chunk_index=index,
                content=chunk,
                char_count=len(chunk),
                embedding=vector,
            )
        )
    db.commit()
    db.refresh(document)
    return document


def _run_experiment(
    db: Session,
    *,
    project: Project,
    dataset: Dataset,
    name: str,
    top_k: int,
) -> None:
    embeddings = get_embedding_provider()
    llm = get_llm_provider()

    experiment = experiments.create_experiment(
        db,
        project=project,
        dataset_id=dataset.id,
        name=name,
        retrieval_top_k=top_k,
        metrics=list(METRIC_NAMES),
    )
    experiments.run_experiment(
        db,
        experiment_id=experiment.id,
        embeddings=embeddings,
        llm=llm,
    )

    db.refresh(experiment)
    if experiment.job_id is not None:
        job = db.get(Job, experiment.job_id)
        if job is not None:
            job.status = JOB_STATUS_SUCCEEDED
            job.attempts = max(job.attempts, 1)
            job.finished_at = datetime.now(UTC)
            job.error = None
            db.commit()


def _seed_query_traces(
    db: Session,
    *,
    user: User,
    project: Project,
) -> None:
    embeddings = get_embedding_provider()
    llm = get_llm_provider()
    for question in DEMO_QUERIES:
        try:
            result = query.answer_query(
                db,
                owner=user,
                project=project,
                question=question,
                top_k=get_settings().retrieval_top_k,
                embedding_provider=embeddings,
                llm_provider=llm,
            )
        except Exception:  # noqa: BLE001 - demo queries are best-effort
            logger.exception("Unable to seed demo query trace")
            db.rollback()
            continue

        traces.record_trace(
            db,
            project=project,
            kind=TRACE_KIND_QUERY,
            status=TRACE_STATUS_SUCCEEDED,
            question=question,
            answer=result.answer,
            provider=result.provider,
            model=result.model,
            usage=result.usage,
            retrieval_ms=result.retrieval_ms,
            generation_ms=result.generation_ms,
            latency_ms=result.latency_ms,
            chunks=traces.chunk_payload(result.chunks),
            events=[
                TraceEventInput(
                    name="retrieval",
                    status=TRACE_STATUS_SUCCEEDED,
                    duration_ms=result.retrieval_ms,
                    detail={"chunk_count": len(result.chunks)},
                ),
                TraceEventInput(
                    name="generation",
                    status=TRACE_STATUS_SUCCEEDED,
                    duration_ms=result.generation_ms,
                    detail={"provider": result.provider, "model": result.model},
                ),
            ],
        )


def seed_demo(db: Session, *, reset: bool = False) -> bool:
    """Create demo data if missing. Returns ``True`` when data was created."""
    settings = get_settings()
    existing = db.scalar(select(User).where(User.email == settings.demo_email))

    if existing is not None and not existing.is_demo:
        raise RuntimeError(
            f"User {settings.demo_email} already exists and is not a demo user. "
            "Choose a different DEMO_EMAIL or remove the conflicting account."
        )

    if existing is not None and not reset:
        logger.info("Demo data already present for %s", settings.demo_email)
        return False

    if existing is not None:
        logger.info("Resetting demo data for %s", settings.demo_email)
        db.delete(existing)
        db.commit()

    user = User(
        email=settings.demo_email,
        hashed_password=hash_password(uuid.uuid4().hex),
        full_name="EvalForge Demo",
        is_demo=True,
    )
    db.add(user)
    db.flush()

    workspace = Workspace(name=DEMO_WORKSPACE_NAME, owner_id=user.id)
    db.add(workspace)
    db.flush()

    project = Project(
        workspace_id=workspace.id,
        name=DEMO_PROJECT_NAME,
        description=DEMO_PROJECT_DESCRIPTION,
    )
    db.add(project)
    db.flush()

    try:
        embeddings = get_embedding_provider()
        for document in DEMO_DOCUMENTS:
            _create_document(
                db,
                project=project,
                filename=document["filename"],
                content=document["content"],
                embeddings=embeddings,
            )

        dataset = Dataset(
            project_id=project.id,
            name=DEMO_DATASET_NAME,
            description=(
                "Sample support questions with expected answers, used by the seeded "
                "experiments. This dataset is read-only in the public demo."
            ),
        )
        db.add(dataset)
        db.flush()

        for index, example in enumerate(DEMO_EXAMPLES):
            db.add(
                DatasetExample(
                    dataset_id=dataset.id,
                    question=example["question"],
                    expected_answer=example["expected_answer"],
                    reference_context=example.get("reference_context"),
                    example_metadata={"source": "demo", "position": index},
                )
            )
        db.commit()

        _run_experiment(
            db,
            project=project,
            dataset=dataset,
            name="Baseline · top-2 retrieval",
            top_k=2,
        )
        _run_experiment(
            db,
            project=project,
            dataset=dataset,
            name="Wider retrieval · top-4",
            top_k=4,
        )
        _seed_query_traces(db, user=user, project=project)
    except Exception:
        logger.exception("Demo seed failed; rolling back demo user")
        db.rollback()
        db.delete(user)
        db.commit()
        raise

    logger.info(
        "Seeded demo data: user=%s project=%s documents=%d examples=%d",
        user.email,
        project.name,
        len(DEMO_DOCUMENTS),
        len(DEMO_EXAMPLES),
    )
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed the EvalForge public demo data.")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Delete and recreate the demo user and all seeded data.",
    )
    args = parser.parse_args()

    settings = get_settings()
    configure_logging(settings.log_level)

    with get_session_factory()() as db:
        created = seed_demo(db, reset=args.reset)
    print("Demo data seeded." if created else "Demo data already exists (use --reset to recreate).")


if __name__ == "__main__":
    main()
