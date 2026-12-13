from __future__ import annotations

from app.evaluation import METRIC_NAMES, EvaluationInput, evaluate_all
from app.evaluation.metrics import (
    ANSWER_RELEVANCY,
    ANSWER_SIMILARITY,
    CONTEXT_PRECISION,
    CONTEXT_RECALL,
    FAITHFULNESS,
    answer_relevancy,
    answer_similarity,
    context_precision,
    context_recall,
    faithfulness,
)
from app.providers.base import LLMResult
from app.providers.embeddings import HashEmbeddingProvider
from app.providers.llm import MockLLMProvider


def _input(**overrides) -> EvaluationInput:
    values = {
        "question": "What does cosine similarity compare?",
        "expected_answer": "It compares the angle between two vectors.",
        "generated_answer": "Cosine similarity compares vectors by angle.",
        "retrieved_contexts": [
            "Cosine similarity measures the angle between two vectors.",
            "Sourdough bread needs flour and water.",
        ],
        "reference_context": "Cosine similarity compares vectors by angle.",
    }
    values.update(overrides)
    return EvaluationInput(**values)


class FakeJudge:
    name = "fake-judge"
    model = "fake-judge-1"

    def __init__(self, text: str = '{"score": 0.75, "reason": "supported"}') -> None:
        self.text = text
        self.calls = 0

    def generate(self, prompt) -> LLMResult:
        self.calls += 1
        return LLMResult(text=self.text, provider=self.name, model=self.model)


def test_context_metrics_reward_relevant_context() -> None:
    data = _input(
        expected_answer="alpha beta gamma",
        reference_context="alpha beta gamma",
        retrieved_contexts=["alpha beta gamma in context", "unrelated text"],
    )
    precision = context_precision(data)
    recall = context_recall(data)
    assert precision.score == 0.5
    assert precision.details["relevant_chunks"] == 1
    assert recall.score > 0.9
    assert recall.details["missing_tokens"] == []


def test_answer_similarity_and_relevancy_use_embeddings() -> None:
    embeddings = HashEmbeddingProvider(256)
    close = answer_similarity(
        _input(
            generated_answer="It compares vectors by angle.",
            expected_answer="It compares the angle between two vectors.",
        ),
        embeddings,
    )
    far = answer_similarity(
        _input(
            generated_answer="Sourdough bread needs flour and water.",
            expected_answer="It compares the angle between two vectors.",
        ),
        embeddings,
    )
    assert 0.0 <= far.score < close.score <= 1.0
    assert close.method == "embedding_cosine"
    assert close.evaluator_model == "hash-256"

    relevant = answer_relevancy(_input(), embeddings, llm=None, enable_judge=False)
    irrelevant = answer_relevancy(
        _input(generated_answer="Sourdough bread needs flour and water."),
        embeddings,
        llm=None,
        enable_judge=False,
    )
    assert relevant.score > irrelevant.score
    assert irrelevant.evaluator_model == "hash-256"


def test_faithfulness_heuristic_supported_and_unsupported() -> None:
    supported = faithfulness(
        _input(
            generated_answer="Cosine similarity compares vectors.",
            retrieved_contexts=["Cosine similarity compares vectors."],
        ),
        llm=None,
        enable_judge=False,
    )
    unsupported = faithfulness(
        _input(
            generated_answer="Bananas contain potassium.",
            retrieved_contexts=["Cosine similarity compares vectors."],
        ),
        llm=None,
        enable_judge=False,
    )
    assert supported.score == 1.0
    assert unsupported.score == 0.0
    assert unsupported.method == "custom_heuristic"


def test_llm_judge_records_model_and_prompt_version() -> None:
    judge = FakeJudge()
    result = faithfulness(_input(), llm=judge, enable_judge=True)
    assert result.score == 0.75
    assert result.method == "llm_judge"
    assert result.evaluator_model == "fake-judge-1"
    assert result.version == "faithfulness-judge-v1"
    assert result.details["prompt_version"] == "faithfulness-judge-v1"
    assert judge.calls == 1


def test_llm_judge_failure_falls_back_to_heuristic() -> None:
    judge = FakeJudge(text="not json at all")
    result = faithfulness(_input(), llm=judge, enable_judge=True)
    assert result.method == "custom_heuristic"
    assert result.error is not None
    assert "judge_error" in result.details


def test_mock_provider_skips_llm_judge() -> None:
    result = faithfulness(_input(), llm=MockLLMProvider(), enable_judge=True)
    assert result.method == "custom_heuristic"


def test_evaluate_all_returns_all_metrics_and_configuration() -> None:
    report = evaluate_all(
        _input(),
        embeddings=HashEmbeddingProvider(256),
        llm=MockLLMProvider(),
    )
    assert set(report.metrics) == set(METRIC_NAMES)
    assert all(0.0 <= metric.score <= 1.0 for metric in report.metrics.values())
    assert report.configuration["embedding_model"] == "hash-256"
    assert report.configuration["llm_judge_enabled"] is False
    assert set(report.configuration["metric_versions"]) == set(METRIC_NAMES)
    assert report.metrics[CONTEXT_PRECISION].version == "context-precision-heuristic-v1"
    assert report.metrics[CONTEXT_RECALL].version == "context-recall-heuristic-v1"
    assert report.metrics[ANSWER_SIMILARITY].version == "answer-similarity-embedding-v1"
    assert report.metrics[FAITHFULNESS].version == "faithfulness-heuristic-v1"
    assert report.metrics[ANSWER_RELEVANCY].version == "answer-relevancy-embedding-v1"
