"""Transparent evaluation metrics and an optional LLM-as-a-judge path.

The heuristic metrics are deliberately simple and documented. They are **custom
approximations**, not canonical RAGAS metrics, and scores are not claims of factual
correctness.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any

from app.evaluation.text import token_set
from app.providers.base import EmbeddingProvider, LLMProvider, Prompt

CONTEXT_PRECISION = "context_precision"
CONTEXT_RECALL = "context_recall"
ANSWER_SIMILARITY = "answer_similarity"
FAITHFULNESS = "faithfulness"
ANSWER_RELEVANCY = "answer_relevancy"

METRIC_NAMES = (
    CONTEXT_PRECISION,
    CONTEXT_RECALL,
    ANSWER_SIMILARITY,
    FAITHFULNESS,
    ANSWER_RELEVANCY,
)

CONTEXT_PRECISION_VERSION = "context-precision-heuristic-v1"
CONTEXT_RECALL_VERSION = "context-recall-heuristic-v1"
ANSWER_SIMILARITY_VERSION = "answer-similarity-embedding-v1"
FAITHFULNESS_HEURISTIC_VERSION = "faithfulness-heuristic-v1"
FAITHFULNESS_JUDGE_VERSION = "faithfulness-judge-v1"
ANSWER_RELEVANCY_HEURISTIC_VERSION = "answer-relevancy-embedding-v1"
ANSWER_RELEVANCY_JUDGE_VERSION = "answer-relevancy-judge-v1"

_JUDGE_SYSTEM = (
    "You are a strict evaluation judge for a retrieval-augmented generation system. "
    "Return only a JSON object with a numeric 'score' between 0 and 1 and a short "
    "'reason' string. Do not include markdown fences or extra text."
)


@dataclass(frozen=True)
class EvaluationInput:
    question: str
    expected_answer: str
    generated_answer: str
    retrieved_contexts: list[str]
    reference_context: str | None = None


@dataclass(frozen=True)
class MetricResult:
    name: str
    score: float
    method: str
    version: str
    evaluator_model: str | None
    details: dict[str, Any] = field(default_factory=dict)
    error: str | None = None


@dataclass(frozen=True)
class EvaluationReport:
    metrics: dict[str, MetricResult]
    configuration: dict[str, Any]


def _clamp(value: float) -> float:
    return round(max(0.0, min(1.0, value)), 6)


def _cosine(left: list[float], right: list[float]) -> float:
    return sum(a * b for a, b in zip(left, right, strict=True))


def _reference_text(data: EvaluationInput) -> str:
    return data.reference_context or data.expected_answer


def context_precision(data: EvaluationInput) -> MetricResult:
    target = token_set(_reference_text(data))
    contexts = [context for context in data.retrieved_contexts if context.strip()]
    if not contexts or not target:
        score = 0.0
        relevant: list[int] = []
    else:
        relevant = [index for index, context in enumerate(contexts) if token_set(context) & target]
        score = len(relevant) / len(contexts)
    return MetricResult(
        name=CONTEXT_PRECISION,
        score=_clamp(score),
        method="custom_heuristic",
        version=CONTEXT_PRECISION_VERSION,
        evaluator_model=None,
        details={
            "retrieved_chunks": len(contexts),
            "relevant_chunks": len(relevant),
            "relevant_indices": relevant,
        },
    )


def context_recall(data: EvaluationInput) -> MetricResult:
    target = token_set(_reference_text(data))
    context_tokens: set[str] = set()
    for context in data.retrieved_contexts:
        context_tokens |= token_set(context)
    if not target:
        score = 0.0
        covered: set[str] = set()
    else:
        covered = target & context_tokens
        score = len(covered) / len(target)
    return MetricResult(
        name=CONTEXT_RECALL,
        score=_clamp(score),
        method="custom_heuristic",
        version=CONTEXT_RECALL_VERSION,
        evaluator_model=None,
        details={
            "reference_tokens": len(target),
            "covered_tokens": len(covered),
            "missing_tokens": sorted(target - covered)[:20],
        },
    )


def answer_similarity(data: EvaluationInput, embeddings: EmbeddingProvider) -> MetricResult:
    if not data.generated_answer.strip() or not data.expected_answer.strip():
        score = 0.0
        detail = "empty answer"
    else:
        generated, expected = embeddings.embed([data.generated_answer, data.expected_answer])
        score = _clamp(_cosine(generated, expected))
        detail = "cosine similarity of embedding vectors"
    return MetricResult(
        name=ANSWER_SIMILARITY,
        score=score,
        method="embedding_cosine",
        version=ANSWER_SIMILARITY_VERSION,
        evaluator_model=embeddings.model,
        details={"note": detail, "embedding_model": embeddings.model},
    )


def _heuristic_faithfulness(data: EvaluationInput) -> MetricResult:
    answer_tokens = token_set(data.generated_answer)
    context_tokens: set[str] = set()
    for context in data.retrieved_contexts:
        context_tokens |= token_set(context)
    if not answer_tokens:
        score = 0.0
        supported: set[str] = set()
    else:
        supported = answer_tokens & context_tokens
        score = len(supported) / len(answer_tokens)
    return MetricResult(
        name=FAITHFULNESS,
        score=_clamp(score),
        method="custom_heuristic",
        version=FAITHFULNESS_HEURISTIC_VERSION,
        evaluator_model=None,
        details={
            "answer_tokens": len(answer_tokens),
            "supported_tokens": len(supported),
            "unsupported_tokens": sorted(answer_tokens - supported)[:20],
        },
    )


def _heuristic_answer_relevancy(
    data: EvaluationInput, embeddings: EmbeddingProvider
) -> MetricResult:
    if not data.generated_answer.strip() or not data.question.strip():
        score = 0.0
        detail = "empty question or answer"
    else:
        question, answer = embeddings.embed([data.question, data.generated_answer])
        score = _clamp(_cosine(question, answer))
        detail = "cosine similarity of question and answer embeddings"
    return MetricResult(
        name=ANSWER_RELEVANCY,
        score=score,
        method="embedding_cosine",
        version=ANSWER_RELEVANCY_HEURISTIC_VERSION,
        evaluator_model=embeddings.model,
        details={"note": detail, "embedding_model": embeddings.model},
    )


def _parse_judge_score(text: str) -> tuple[float, str]:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match is None:
        raise ValueError("Judge response did not contain a JSON object")
    payload = json.loads(match.group(0))
    score = float(payload["score"])
    if not 0.0 <= score <= 1.0:
        raise ValueError("Judge score must be between 0 and 1")
    reason = str(payload.get("reason", ""))[:500]
    return score, reason


def _judge(
    *,
    llm: LLMProvider,
    system: str,
    user: str,
) -> tuple[float, str, str]:
    result = llm.generate(Prompt(system=system, user=user, question="", context=""))
    score, reason = _parse_judge_score(result.text)
    return score, reason, result.model


def _faithfulness_prompt(data: EvaluationInput) -> str:
    contexts = "\n\n".join(
        f"[{index}] {context}" for index, context in enumerate(data.retrieved_contexts, start=1)
    )
    return (
        f"CONTEXT:\n{contexts or '(none)'}\n\n"
        f"ANSWER:\n{data.generated_answer}\n\n"
        "Judge whether every claim in the ANSWER is supported by the CONTEXT. "
        'Return JSON like {"score": 0.0, "reason": "..."}.'
    )


def _relevancy_prompt(data: EvaluationInput) -> str:
    return (
        f"QUESTION:\n{data.question}\n\n"
        f"ANSWER:\n{data.generated_answer}\n\n"
        "Judge how directly the ANSWER addresses the QUESTION. "
        'Return JSON like {"score": 0.0, "reason": "..."}.'
    )


def _with_judge(
    *,
    name: str,
    judge_version: str,
    fallback: Callable[[], MetricResult],
    llm: LLMProvider | None,
    enabled: bool,
    user_prompt: Callable[[], str],
) -> MetricResult:
    if not enabled or llm is None or llm.name == "mock":
        return fallback()
    try:
        score, reason, model = _judge(llm=llm, system=_JUDGE_SYSTEM, user=user_prompt())
    except Exception as exc:  # noqa: BLE001 - judge failures must not break evaluation
        result = fallback()
        return replace(
            result,
            details={
                **result.details,
                "judge_error": f"LLM judge failed ({type(exc).__name__}); used heuristic",
            },
            error="LLM judge failed; heuristic fallback used",
        )
    return MetricResult(
        name=name,
        score=_clamp(score),
        method="llm_judge",
        version=judge_version,
        evaluator_model=model,
        details={"reason": reason, "judge_model": model, "prompt_version": judge_version},
    )


def faithfulness(
    data: EvaluationInput, *, llm: LLMProvider | None, enable_judge: bool
) -> MetricResult:
    return _with_judge(
        name=FAITHFULNESS,
        judge_version=FAITHFULNESS_JUDGE_VERSION,
        fallback=lambda: _heuristic_faithfulness(data),
        llm=llm,
        enabled=enable_judge,
        user_prompt=lambda: _faithfulness_prompt(data),
    )


def answer_relevancy(
    data: EvaluationInput,
    embeddings: EmbeddingProvider,
    *,
    llm: LLMProvider | None,
    enable_judge: bool,
) -> MetricResult:
    return _with_judge(
        name=ANSWER_RELEVANCY,
        judge_version=ANSWER_RELEVANCY_JUDGE_VERSION,
        fallback=lambda: _heuristic_answer_relevancy(data, embeddings),
        llm=llm,
        enabled=enable_judge,
        user_prompt=lambda: _relevancy_prompt(data),
    )


def evaluate_all(
    data: EvaluationInput,
    *,
    embeddings: EmbeddingProvider,
    llm: LLMProvider | None,
    enable_judge: bool = False,
) -> EvaluationReport:
    results = [
        context_precision(data),
        context_recall(data),
        answer_similarity(data, embeddings),
        faithfulness(data, llm=llm, enable_judge=enable_judge),
        answer_relevancy(data, embeddings, llm=llm, enable_judge=enable_judge),
    ]
    metrics = {result.name: result for result in results}
    configuration = {
        "metric_versions": {result.name: result.version for result in results},
        "metric_methods": {result.name: result.method for result in results},
        "embedding_model": embeddings.model,
        "llm_judge_enabled": enable_judge,
        "llm_judge_model": llm.model if enable_judge and llm is not None else None,
    }
    return EvaluationReport(metrics=metrics, configuration=configuration)
