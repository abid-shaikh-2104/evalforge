# Evaluation

> Status: **M5 implemented**. Metrics live in `backend/app/evaluation`, are invoked per
> example by experiment runs, and are persisted in `experiment_results.metrics`.

## Honesty requirements

- Every implemented metric is a **custom approximation**, never a canonical RAGAS metric.
- Semantic similarity is not factual correctness.
- An LLM judge is not ground truth.
- Each metric result records its method, metric/prompt version, and evaluator model where
  applicable.
- No performance benchmarks or results are fabricated.

## Implemented metrics

All scores are rounded to six decimals and clamped to `[0, 1]`. Inputs:
`question`, `expected_answer`, `generated_answer`, `retrieved_contexts`, and optional
`reference_context`. When `reference_context` is absent, the expected answer is used as the
reference text.

Token-based metrics use lower-cased `[a-z0-9]+` tokens with a small English stopword list
and drop single-character tokens. This is lexical, not semantic.

| Metric | Method | Version | Definition |
|---|---|---|---|
| Context Precision | Custom heuristic | `context-precision-heuristic-v1` | Fraction of retrieved chunks that share at least one content token with the reference text. `0` when there are no chunks or no reference tokens. |
| Context Recall | Custom heuristic | `context-recall-heuristic-v1` | Fraction of reference-text tokens covered by the union of retrieved contexts. Missing tokens are reported (first 20). |
| Answer Similarity | Embedding cosine | `answer-similarity-embedding-v1` | Cosine similarity between generated-answer and expected-answer embeddings, clamped to `[0, 1]`. Uses the configured embedding provider (`hash-256` by default). |
| Faithfulness | Custom heuristic or LLM judge | `faithfulness-heuristic-v1` / `faithfulness-judge-v1` | Heuristic: fraction of generated-answer tokens present in the retrieved contexts. Judge: 0–1 support score returned as JSON. |
| Answer Relevancy | Embedding cosine or LLM judge | `answer-relevancy-embedding-v1` / `answer-relevancy-judge-v1` | Cosine similarity between question and generated-answer embeddings, or a judge score for how directly the answer addresses the question. |

### Evaluator record

Each `MetricResult` contains:

- `name`, `score` (0–1), `method` (`custom_heuristic`, `embedding_cosine`, `llm_judge`),
  `version`, `evaluator_model`, `details`, and optional `error`.
- `details` includes counts, missing/unsupported tokens, similarity notes, and for judge
  runs the judge reason, judge model, and prompt version.

`evaluate_all(...)` returns a report with all five metrics plus a configuration block:
metric versions, methods, embedding model, whether the judge was enabled, and the judge
model when enabled.

## Optional LLM-as-a-judge

- Disabled by default (`ENABLE_LLM_JUDGE=false`) and skipped when the provider is `mock`.
- When enabled with a hosted provider, faithfulness and answer relevancy prompt the model
  for a JSON object `{"score": <0..1>, "reason": "<short>"}`.
- Judge output is parsed strictly. A provider error, malformed output, or out-of-range
  score falls back to the heuristic; the fallback keeps `method=custom_heuristic` and
  records `error` plus a `judge_error` detail.
- The judge model, prompt version, and reason are recorded. A judge score is still not
  ground truth.

## Limitations

- Context precision/recall are lexical approximations; they cannot recognise paraphrase,
  entailment, or correctness.
- Answer similarity/relevancy use hashing embeddings by default, which capture lexical
  overlap rather than deep semantics.
- Faithfulness heuristics can be fooled by copying context tokens without making a
  correct claim.
- LLM judges can be biased, inconsistent, and prompt-sensitive; they are not a substitute
  for human review.
- No metric here is labelled as RAGAS-compatible.

## Experiment execution and aggregation

- Creating an experiment snapshots the dataset metadata, retrieval settings, embedding and
  LLM providers/models, selected metrics, judge setting, and metric versions in a JSONB
  `config` written once at creation.
- The worker runs each dataset example through retrieval and generation, then evaluates it
  with the selected metrics. The result row stores the snapshotted question/expected
  answer/reference context/metadata, answer, provider/model/usage, timings, retrieved
  chunks, per-metric results, and any sanitised error.
- Per-example failures are recorded and do not abort sibling examples. The experiment
  finishes `succeeded` only when every example succeeded; otherwise it is `failed` with
  success/failure counts and a summary error while the failed rows retain details.
- Aggregate metrics are computed over successful examples as `mean`, `min`, `max`, and
  `count` per selected metric, plus total duration. Failed examples are excluded from the
  aggregate and visible in the result list.
- Duplicate job delivery is safe: an already-succeeded experiment is not recomputed, and a
  retried job replaces result rows under a unique `(experiment_id, position)` constraint.
- Job-level unexpected failures use bounded retry/backoff. Provider errors are recorded as
  per-example failures rather than triggering repeated whole-experiment retries.

## Reproducibility

M5 experiments persist an immutable configuration snapshot at creation: dataset metadata,
retrieval settings, embedding/provider/model configuration, metric versions, judge setting,
and prompt versions. Historical results remain interpretable even when dataset rows,
project settings, or provider configuration change later.
