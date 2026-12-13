import { useState } from 'react'
import type { FormEvent } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'

import { ApiError, compareExperiments, listExperiments } from '../services/api'
import { statusClass } from './experimentStatus'
import type {
  ComparisonResultView,
  ExampleComparisonView,
  ExperimentComparison as ExperimentComparisonResult,
  Project,
} from '../types/api'

const inputClass =
  'w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none transition-colors placeholder:text-slate-600 focus:border-indigo-500'

const METRIC_LABELS: Record<string, string> = {
  context_precision: 'Context precision',
  context_recall: 'Context recall',
  answer_similarity: 'Answer similarity',
  faithfulness: 'Faithfulness',
  answer_relevancy: 'Answer relevancy',
}

function errorMessage(error: unknown): string | null {
  if (error instanceof ApiError) {
    return error.message
  }
  if (error) {
    return 'Something went wrong. Please try again.'
  }
  return null
}

function metricLabel(name: string): string {
  return METRIC_LABELS[name] ?? name
}

function experimentLabel(experiment: { id: string; name: string | null }): string {
  if (experiment.name) {
    return experiment.name
  }
  return `Experiment ${experiment.id.slice(0, 8)}`
}

function formatNumber(value: number | null | undefined, digits = 3): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return '—'
  }
  return value.toFixed(digits)
}

function formatDelta(value: number | null): string {
  if (value === null) {
    return '—'
  }
  return `${value > 0 ? '+' : ''}${value.toFixed(3)}`
}

function deltaClass(value: number | null): string {
  if (value === null || value === 0) {
    return 'text-slate-400'
  }
  return value > 0 ? 'text-emerald-300' : 'text-rose-300'
}

export function ExperimentComparison({
  token,
  project,
}: {
  token: string
  project: Project
}) {
  const [baseExperimentId, setBaseExperimentId] = useState('')
  const [candidateExperimentId, setCandidateExperimentId] = useState('')
  const [formError, setFormError] = useState<string | null>(null)

  const experimentsQuery = useQuery({
    queryKey: ['experiments', token, project.id],
    queryFn: () => listExperiments(token, project.id),
  })
  const experiments = experimentsQuery.data ?? []

  const comparisonMutation = useMutation({
    mutationFn: (payload: { baseId: string; candidateId: string }) =>
      compareExperiments(token, payload.baseId, payload.candidateId),
    onSuccess: () => setFormError(null),
    onError: (error) => setFormError(errorMessage(error)),
  })

  function handleCompare(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!baseExperimentId || !candidateExperimentId) {
      setFormError('Select both experiments to compare.')
      return
    }
    if (baseExperimentId === candidateExperimentId) {
      setFormError('Select two different experiments.')
      return
    }
    setFormError(null)
    comparisonMutation.mutate({
      baseId: baseExperimentId,
      candidateId: candidateExperimentId,
    })
  }

  return (
    <section className="rounded-xl border border-slate-800 bg-slate-900/40 p-6">
      <div>
        <h2 className="text-base font-semibold text-white">Compare experiments</h2>
        <p className="mt-1 text-sm text-slate-400">
          Compare a base run against a candidate to see metric deltas, configuration
          changes, and per-example outcomes.
        </p>
      </div>

      <form className="mt-4 space-y-3" onSubmit={handleCompare}>
        <div className="grid gap-3 md:grid-cols-2">
          <label className="text-xs text-slate-400">
            Base experiment
            <select
              className={`${inputClass} mt-1`}
              value={baseExperimentId}
              onChange={(event) => setBaseExperimentId(event.target.value)}
            >
              <option value="">Select base experiment…</option>
              {experiments.map((experiment) => (
                <option key={experiment.id} value={experiment.id}>
                  {experimentLabel(experiment)} ({experiment.status})
                </option>
              ))}
            </select>
          </label>
          <label className="text-xs text-slate-400">
            Candidate experiment
            <select
              className={`${inputClass} mt-1`}
              value={candidateExperimentId}
              onChange={(event) => setCandidateExperimentId(event.target.value)}
            >
              <option value="">Select candidate experiment…</option>
              {experiments.map((experiment) => (
                <option key={experiment.id} value={experiment.id}>
                  {experimentLabel(experiment)} ({experiment.status})
                </option>
              ))}
            </select>
          </label>
        </div>

        {errorMessage(experimentsQuery.error) ? (
          <p className="text-sm text-rose-300">{errorMessage(experimentsQuery.error)}</p>
        ) : null}
        {experiments.length === 0 && !experimentsQuery.isLoading ? (
          <p className="text-sm text-slate-500">
            Run at least two experiments in this project to compare them.
          </p>
        ) : null}

        <div className="flex flex-wrap items-center justify-between gap-3">
          {formError ? (
            <p className="text-sm text-rose-300">{formError}</p>
          ) : (
            <p className="text-xs text-slate-500">
              Only experiments in {project.name} are available.
            </p>
          )}
          <button
            type="submit"
            disabled={
              comparisonMutation.isPending ||
              !baseExperimentId ||
              !candidateExperimentId
            }
            className="shrink-0 rounded-lg bg-indigo-500 px-3 py-2 text-sm font-medium text-white transition-colors hover:bg-indigo-400 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {comparisonMutation.isPending ? 'Comparing…' : 'Compare'}
          </button>
        </div>
      </form>

      {comparisonMutation.data ? (
        <ComparisonResult comparison={comparisonMutation.data} />
      ) : null}
    </section>
  )
}

function ComparisonResult({ comparison }: { comparison: ExperimentComparisonResult }) {
  return (
    <div className="mt-6 space-y-4">
      <div className="grid gap-3 sm:grid-cols-2">
        <SummaryCard
          title="Base"
          name={comparison.base_name}
          id={comparison.base_id}
          status={comparison.base_status}
          exampleCount={comparison.base_example_count}
          failedCount={comparison.base_failed_count}
          latencyMs={comparison.base_latency_ms}
        />
        <SummaryCard
          title="Candidate"
          name={comparison.candidate_name}
          id={comparison.candidate_id}
          status={comparison.candidate_status}
          exampleCount={comparison.candidate_example_count}
          failedCount={comparison.candidate_failed_count}
          latencyMs={comparison.candidate_latency_ms}
        />
      </div>

      <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-white">Metric deltas</h3>
          <span className="text-xs text-slate-500">
            {comparison.same_dataset ? 'Same dataset' : 'Different datasets'}
            {comparison.latency_delta_ms !== null
              ? ` · latency ${formatDelta(comparison.latency_delta_ms)} ms`
              : ''}
          </span>
        </div>
        {comparison.metric_deltas.length === 0 ? (
          <p className="mt-2 text-sm text-slate-500">No metrics were recorded.</p>
        ) : (
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="text-xs uppercase tracking-wide text-slate-500">
                  <th className="py-1 pr-3 font-medium">Metric</th>
                  <th className="py-1 pr-3 font-medium">Base</th>
                  <th className="py-1 pr-3 font-medium">Candidate</th>
                  <th className="py-1 font-medium">Delta</th>
                </tr>
              </thead>
              <tbody>
                {comparison.metric_deltas.map((delta) => (
                  <tr key={delta.name} className="border-t border-slate-800">
                    <td className="py-2 pr-3 text-slate-300">{metricLabel(delta.name)}</td>
                    <td className="py-2 pr-3 text-slate-400">
                      {formatNumber(delta.base_mean)}
                    </td>
                    <td className="py-2 pr-3 text-slate-400">
                      {formatNumber(delta.candidate_mean)}
                    </td>
                    <td className={`py-2 font-medium ${deltaClass(delta.delta)}`}>
                      {formatDelta(delta.delta)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-4">
        <h3 className="text-sm font-semibold text-white">Configuration differences</h3>
        {comparison.config_differences.length === 0 ? (
          <p className="mt-2 text-sm text-slate-500">
            The two experiments used identical configuration.
          </p>
        ) : (
          <div className="mt-3 space-y-2">
            {comparison.config_differences.map((difference) => (
              <div
                key={difference.path}
                className="grid gap-1 rounded-md border border-slate-800 bg-slate-950 p-2 text-xs sm:grid-cols-[minmax(0,12rem)_minmax(0,1fr)_minmax(0,1fr)] sm:gap-3"
              >
                <span className="font-mono text-slate-400">{difference.path}</span>
                <span className="text-rose-300">
                  base: {formatConfigValue(difference.base)}
                </span>
                <span className="text-emerald-300">
                  candidate: {formatConfigValue(difference.candidate)}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-4">
        <h3 className="text-sm font-semibold text-white">
          Per-example comparison ({comparison.examples.length})
        </h3>
        {comparison.examples.length === 0 ? (
          <p className="mt-2 text-sm text-slate-500">No example results found.</p>
        ) : (
          <div className="mt-3 max-h-96 space-y-2 overflow-y-auto pr-1">
            {comparison.examples.map((example) => (
              <ExampleRow key={example.key} example={example} />
            ))}
          </div>
        )}
      </div>
    </div>
  )
}

function SummaryCard({
  title,
  name,
  id,
  status,
  exampleCount,
  failedCount,
  latencyMs,
}: {
  title: string
  name: string | null
  id: string
  status: string
  exampleCount: number
  failedCount: number
  latencyMs: number | null
}) {
  return (
    <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-4">
      <div className="flex items-center justify-between gap-2">
        <p className="text-[11px] uppercase tracking-wide text-slate-500">{title}</p>
        <span
          className={`rounded-full border px-2 py-0.5 text-[11px] uppercase tracking-wide ${statusClass(status)}`}
        >
          {status}
        </span>
      </div>
      <p className="mt-2 text-sm font-medium text-white">
        {name ?? `Experiment ${id.slice(0, 8)}`}
      </p>
      <p className="mt-1 text-xs text-slate-500">
        {exampleCount} examples · {failedCount} failed
        {latencyMs !== null ? ` · ${(latencyMs / 1000).toFixed(2)}s` : ''}
      </p>
    </div>
  )
}

function ExampleRow({ example }: { example: ExampleComparisonView }) {
  return (
    <article className="rounded-lg border border-slate-800 bg-slate-950 p-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <p className="text-sm font-medium text-slate-200">{example.question}</p>
        <div className="flex gap-2">
          <StatusPill label="Base" result={example.base_result} />
          <StatusPill label="Candidate" result={example.candidate_result} />
        </div>
      </div>

      {example.reference_context ? (
        <p className="mt-1 text-xs text-slate-500">
          Reference: {example.reference_context}
        </p>
      ) : null}

      <div className="mt-2 grid gap-2 md:grid-cols-2">
        <AnswerBlock
          label="Base"
          result={example.base_result}
          metrics={example.base_metrics}
        />
        <AnswerBlock
          label="Candidate"
          result={example.candidate_result}
          metrics={example.candidate_metrics}
        />
      </div>
    </article>
  )
}

function StatusPill({
  label,
  result,
}: {
  label: string
  result: ComparisonResultView | null
}) {
  const status = result?.status ?? 'missing'
  return (
    <span className="flex items-center gap-1 text-[10px] uppercase tracking-wide text-slate-500">
      {label}
      <span className={`rounded-full border px-2 py-0.5 ${statusClass(status)}`}>
        {status}
      </span>
    </span>
  )
}

function AnswerBlock({
  label,
  result,
  metrics,
}: {
  label: string
  result: ComparisonResultView | null
  metrics: Record<string, number>
}) {
  return (
    <div className="rounded-md border border-slate-800 bg-slate-900/40 p-2">
      <p className="text-[11px] uppercase tracking-wide text-slate-500">{label}</p>
      {result?.answer ? (
        <p className="mt-1 whitespace-pre-wrap text-xs text-slate-300">{result.answer}</p>
      ) : (
        <p className="mt-1 text-xs text-slate-500">No answer recorded.</p>
      )}
      {Object.keys(metrics).length > 0 ? (
        <div className="mt-2 flex flex-wrap gap-1">
          {Object.entries(metrics).map(([metric, value]) => (
            <span
              key={metric}
              className="rounded-md border border-slate-700 px-1.5 py-0.5 text-[10px] text-slate-400"
            >
              {metricLabel(metric)}: {value.toFixed(3)}
            </span>
          ))}
        </div>
      ) : null}
      {result?.error ? (
        <p className="mt-1 text-xs text-rose-300">{result.error}</p>
      ) : null}
    </div>
  )
}

function formatConfigValue(value: unknown): string {
  if (value === null || value === undefined) {
    return 'none'
  }
  if (typeof value === 'object') {
    return JSON.stringify(value)
  }
  return String(value)
}
