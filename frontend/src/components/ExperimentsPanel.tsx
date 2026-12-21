import { useState } from 'react'
import type { FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import {
  ApiError,
  createExperiment,
  getExperiment,
  listDatasets,
  listExperimentResults,
  listExperiments,
} from '../services/api'
import { ExecutionTimeline } from './ExecutionTimeline'
import { statusClass } from './experimentStatus'
import type { ExperimentItem, Project } from '../types/api'

interface ExperimentsPanelProps {
  token: string
  project: Project
  readOnly?: boolean
}

const METRIC_OPTIONS = [
  { id: 'context_precision', label: 'Context precision' },
  { id: 'context_recall', label: 'Context recall' },
  { id: 'answer_similarity', label: 'Answer similarity' },
  { id: 'faithfulness', label: 'Faithfulness' },
  { id: 'answer_relevancy', label: 'Answer relevancy' },
] as const

const DEFAULT_METRICS = METRIC_OPTIONS.map((metric) => metric.id)
const TERMINAL_STATUSES = new Set(['succeeded', 'failed'])

const inputClass =
  'w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none transition-colors placeholder:text-slate-600 focus:border-indigo-500'

function errorMessage(error: unknown): string | null {
  if (error instanceof ApiError) {
    return error.message
  }
  if (error) {
    return 'Something went wrong. Please try again.'
  }
  return null
}

function formatDate(value: string): string {
  return new Date(value).toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function metricLabel(name: string): string {
  return METRIC_OPTIONS.find((metric) => metric.id === name)?.label ?? name
}

function experimentName(experiment: ExperimentItem): string {
  return experiment.name ?? `Experiment ${experiment.id.slice(0, 8)}`
}

export function ExperimentsPanel({ token, project, readOnly = false }: ExperimentsPanelProps) {
  const queryClient = useQueryClient()

  const [selectedDatasetId, setSelectedDatasetId] = useState('')
  const [selectedExperimentId, setSelectedExperimentId] = useState<string | null>(null)
  const [name, setName] = useState('')
  const [topK, setTopK] = useState('5')
  const [metrics, setMetrics] = useState<string[]>([...DEFAULT_METRICS])
  const [formError, setFormError] = useState<string | null>(null)

  const datasetsQuery = useQuery({
    queryKey: ['datasets', token, project.id],
    queryFn: () => listDatasets(token, project.id),
  })
  const datasets = datasetsQuery.data ?? []
  const selectedDataset = datasets.find((dataset) => dataset.id === selectedDatasetId) ?? null

  const experimentsQuery = useQuery({
    queryKey: ['experiments', token, project.id],
    queryFn: () => listExperiments(token, project.id),
    refetchInterval: (query) => {
      const data = query.state.data
      return data?.some((experiment) => !TERMINAL_STATUSES.has(experiment.status))
        ? 2000
        : false
    },
  })
  const experiments = experimentsQuery.data ?? []

  const detailQuery = useQuery({
    queryKey: ['experiment', token, selectedExperimentId],
    queryFn: () => getExperiment(token, selectedExperimentId ?? ''),
    enabled: selectedExperimentId !== null,
    refetchInterval: (query) => {
      const status = query.state.data?.status
      return status && !TERMINAL_STATUSES.has(status) ? 2000 : false
    },
  })
  const selectedExperiment =
    detailQuery.data ??
    experiments.find((experiment) => experiment.id === selectedExperimentId) ??
    null

  const resultsQuery = useQuery({
    queryKey: ['experiment-results', token, selectedExperimentId],
    queryFn: () => listExperimentResults(token, selectedExperimentId ?? ''),
    enabled: selectedExperimentId !== null,
    refetchInterval: (query) => {
      const status = detailQuery.data?.status
      const data = query.state.data
      return status && !TERMINAL_STATUSES.has(status)
        ? 2000
        : data && data.length === 0 && status === 'running'
          ? 2000
          : false
    },
  })
  const results = resultsQuery.data ?? []

  const createExperimentMutation = useMutation({
    mutationFn: (payload: {
      dataset_id: string
      name?: string
      retrieval_top_k?: number
      metrics?: string[]
    }) => createExperiment(token, project.id, payload),
    onSuccess: (experiment) => {
      setSelectedExperimentId(experiment.id)
      setName('')
      setFormError(null)
      void queryClient.invalidateQueries({
        queryKey: ['experiments', token, project.id],
      })
      void queryClient.invalidateQueries({
        queryKey: ['experiment', token, experiment.id],
      })
      void queryClient.invalidateQueries({
        queryKey: ['experiment-results', token, experiment.id],
      })
    },
  })

  function toggleMetric(metricId: string) {
    setMetrics((current) =>
      current.includes(metricId)
        ? current.filter((metric) => metric !== metricId)
        : [...current, metricId],
    )
  }

  function handleCreateExperiment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!selectedDatasetId) {
      setFormError('Select a dataset first.')
      return
    }
    if (selectedDataset?.example_count === 0) {
      setFormError('The selected dataset has no examples.')
      return
    }
    if (metrics.length === 0) {
      setFormError('Select at least one evaluation metric.')
      return
    }
    const parsedTopK = Number(topK)
    if (!Number.isInteger(parsedTopK) || parsedTopK < 1 || parsedTopK > 20) {
      setFormError('Top-K must be an integer between 1 and 20.')
      return
    }

    setFormError(null)
    createExperimentMutation.mutate({
      dataset_id: selectedDatasetId,
      name: name.trim() || undefined,
      retrieval_top_k: parsedTopK,
      metrics,
    })
  }

  return (
    <section className="rounded-xl border border-slate-800 bg-slate-900/40 p-6">
      <div>
        <h2 className="text-base font-semibold text-white">Experiments</h2>
        <p className="mt-1 text-sm text-slate-400">
          {project.name} · run a dataset through retrieval, generation, and evaluation
        </p>
      </div>

      {readOnly ? (
        <p className="mt-4 rounded-lg border border-slate-800 bg-slate-950/40 p-3 text-xs text-amber-300/80">
          Launching experiments is disabled in the read-only demo. Open a seeded
          experiment below to inspect metrics, per-example results, and execution
          timelines.
        </p>
      ) : (
        <form className="mt-4 space-y-3 rounded-lg border border-slate-800 bg-slate-950/40 p-4" onSubmit={handleCreateExperiment}>
          <div className="grid gap-3 md:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_7rem]">
            <label className="text-xs text-slate-400">
              Dataset
              <select
                className={`${inputClass} mt-1`}
                value={selectedDatasetId}
                onChange={(event) => setSelectedDatasetId(event.target.value)}
              >
                <option value="">Select a dataset…</option>
                {datasets.map((dataset) => (
                  <option key={dataset.id} value={dataset.id}>
                    {dataset.name} ({dataset.example_count} examples)
                  </option>
                ))}
              </select>
            </label>
            <label className="text-xs text-slate-400">
              Name (optional)
              <input
                className={`${inputClass} mt-1`}
                type="text"
                maxLength={120}
                placeholder="e.g. baseline retrieval"
                value={name}
                onChange={(event) => setName(event.target.value)}
              />
            </label>
            <label className="text-xs text-slate-400">
              Top-K
              <input
                className={`${inputClass} mt-1`}
                type="number"
                min={1}
                max={20}
                value={topK}
                onChange={(event) => setTopK(event.target.value)}
              />
            </label>
          </div>

          <div className="flex flex-wrap gap-x-4 gap-y-2">
            {METRIC_OPTIONS.map((metric) => (
              <label key={metric.id} className="flex items-center gap-2 text-xs text-slate-300">
                <input
                  type="checkbox"
                  className="h-4 w-4 rounded border-slate-600 bg-slate-950 accent-indigo-500"
                  checked={metrics.includes(metric.id)}
                  onChange={() => toggleMetric(metric.id)}
                />
                {metric.label}
              </label>
            ))}
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3">
            {formError ? (
              <p className="text-sm text-rose-300">{formError}</p>
            ) : (
              <p className="text-xs text-slate-500">
                The configuration is snapshotted when the experiment is created.
              </p>
            )}
            <button
              type="submit"
              disabled={
                createExperimentMutation.isPending ||
                !selectedDatasetId ||
                metrics.length === 0
              }
              className="shrink-0 rounded-lg bg-indigo-500 px-3 py-2 text-sm font-medium text-white transition-colors hover:bg-indigo-400 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {createExperimentMutation.isPending ? 'Launching…' : 'Run experiment'}
            </button>
          </div>
        </form>
      )}

      {errorMessage(createExperimentMutation.error) ? (
        <p className="mt-3 text-sm text-rose-300">
          {errorMessage(createExperimentMutation.error)}
        </p>
      ) : null}
      {errorMessage(datasetsQuery.error) ? (
        <p className="mt-3 text-sm text-rose-300">{errorMessage(datasetsQuery.error)}</p>
      ) : null}
      {errorMessage(experimentsQuery.error) ? (
        <p className="mt-3 text-sm text-rose-300">
          {errorMessage(experimentsQuery.error)}
        </p>
      ) : null}

      <div className="mt-5 space-y-2">
        {experimentsQuery.isLoading ? (
          <p className="text-sm text-slate-500">Loading experiments…</p>
        ) : null}
        {!experimentsQuery.isLoading && experiments.length === 0 ? (
          <p className="rounded-lg border border-dashed border-slate-700 px-4 py-6 text-center text-sm text-slate-500">
            No experiments yet. Select a dataset and run one above.
          </p>
        ) : null}

        {experiments.map((experiment) => {
          const active = experiment.id === selectedExperimentId
          return (
            <button
              key={experiment.id}
              type="button"
              onClick={() =>
                setSelectedExperimentId(active ? null : experiment.id)
              }
              className={[
                'block w-full rounded-lg border p-4 text-left transition-colors',
                active
                  ? 'border-indigo-500/60 bg-indigo-500/10'
                  : 'border-slate-800 bg-slate-950/40 hover:border-slate-600',
              ].join(' ')}
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <p className="text-sm font-medium text-white">
                    {experimentName(experiment)}
                  </p>
                  <p className="mt-1 text-xs text-slate-500">
                    {experiment.config.dataset.name} · top {experiment.config.retrieval.top_k} ·{' '}
                    {formatDate(experiment.created_at)}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-xs text-slate-500">
                    {experiment.succeeded_count}/{experiment.example_count}
                  </span>
                  <span
                    className={`rounded-full border px-2 py-0.5 text-[11px] uppercase tracking-wide ${statusClass(experiment.status)}`}
                  >
                    {experiment.status}
                  </span>
                </div>
              </div>
            </button>
          )
        })}
      </div>

      {selectedExperiment ? (
        <div className="mt-5 space-y-4 rounded-lg border border-slate-800 bg-slate-950/40 p-4">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold text-white">
                {experimentName(selectedExperiment)}
              </h3>
              <p className="mt-1 text-xs text-slate-500">
                {selectedExperiment.config.dataset.name} ·{' '}
                {selectedExperiment.config.llm.provider}/{selectedExperiment.config.llm.model} ·{' '}
                {selectedExperiment.config.evaluation.enable_llm_judge
                  ? 'LLM judge'
                  : 'heuristic metrics'}
              </p>
            </div>
            <span
              className={`rounded-full border px-2 py-0.5 text-[11px] uppercase tracking-wide ${statusClass(selectedExperiment.status)}`}
            >
              {selectedExperiment.status}
            </span>
          </div>

          {selectedExperiment.error ? (
            <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-sm text-rose-200">
              {selectedExperiment.error}
            </p>
          ) : null}

          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
              <p className="text-[11px] uppercase tracking-wide text-slate-500">Examples</p>
              <p className="mt-1 text-lg font-semibold text-white">
                {selectedExperiment.succeeded_count}/{selectedExperiment.example_count}
              </p>
            </div>
            {Object.entries(selectedExperiment.aggregate_metrics?.metrics ?? {}).map(
              ([metric, aggregate]) => (
                <div
                  key={metric}
                  className="rounded-lg border border-slate-800 bg-slate-950/60 p-3"
                >
                  <p className="text-[11px] uppercase tracking-wide text-slate-500">
                    {metricLabel(metric)}
                  </p>
                  <p className="mt-1 text-lg font-semibold text-white">
                    {aggregate.mean.toFixed(3)}
                  </p>
                  <p className="text-[11px] text-slate-500">
                    min {aggregate.min.toFixed(3)} · max {aggregate.max.toFixed(3)} · n={aggregate.count}
                  </p>
                </div>
              ),
            )}
          </div>

          <p className="text-xs text-slate-500">
            {selectedExperiment.failed_count > 0
              ? `${selectedExperiment.failed_count} failed examples`
              : 'No failed examples'}
            {selectedExperiment.aggregate_metrics?.duration_ms !== undefined
              ? ` · ${(selectedExperiment.aggregate_metrics.duration_ms / 1000).toFixed(2)}s`
              : ''}
            {' · '}
            metrics: {selectedExperiment.config.evaluation.metrics.map(metricLabel).join(', ')}
          </p>

          {(selectedExperiment.started_at || selectedExperiment.finished_at) && (
            <ExecutionTimeline
              startedAt={selectedExperiment.started_at}
              finishedAt={selectedExperiment.finished_at}
              status={selectedExperiment.status}
            />
          )}

          {errorMessage(detailQuery.error) ? (
            <p className="text-sm text-rose-300">{errorMessage(detailQuery.error)}</p>
          ) : null}
          {errorMessage(resultsQuery.error) ? (
            <p className="text-sm text-rose-300">{errorMessage(resultsQuery.error)}</p>
          ) : null}

          <div className="max-h-[32rem] space-y-2 overflow-y-auto pr-1">
            {resultsQuery.isLoading ? (
              <p className="text-sm text-slate-500">Loading results…</p>
            ) : null}
            {!resultsQuery.isLoading && results.length === 0 ? (
              <p className="rounded-lg border border-dashed border-slate-700 px-4 py-6 text-center text-sm text-slate-500">
                Results will appear when the worker starts processing this experiment.
              </p>
            ) : null}
            {results.map((result) => (
              <article
                key={result.id}
                className="rounded-lg border border-slate-800 bg-slate-950/60 p-3"
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <p className="text-sm font-medium text-slate-200">
                    {result.position + 1}. {result.question}
                  </p>
                  <span
                    className={`rounded-full border px-2 py-0.5 text-[11px] uppercase tracking-wide ${statusClass(result.status)}`}
                  >
                    {result.status}
                  </span>
                </div>
                {result.error ? (
                  <p className="mt-1 text-xs text-rose-300">{result.error}</p>
                ) : null}
                {result.answer ? (
                  <p className="mt-2 whitespace-pre-wrap text-xs text-slate-300">
                    {result.answer}
                  </p>
                ) : null}
                <p className="mt-2 text-xs text-slate-500">
                  Expected: {result.expected_answer}
                </p>
                {Object.keys(result.metrics).length > 0 ? (
                  <div className="mt-2 flex flex-wrap gap-2">
                    {Object.entries(result.metrics).map(([metric, value]) => (
                      <span
                        key={metric}
                        className="rounded-md border border-slate-700 px-2 py-0.5 text-[11px] text-slate-300"
                      >
                        {metricLabel(metric)}: {value.score.toFixed(3)}
                      </span>
                    ))}
                  </div>
                ) : null}
                {result.retrieved_chunks.length > 0 ? (
                  <details className="mt-2">
                    <summary className="cursor-pointer text-xs text-slate-500">
                      Retrieved chunks ({result.retrieved_chunks.length})
                    </summary>
                    <div className="mt-2 space-y-1">
                      {result.retrieved_chunks.map((chunk) => (
                        <div
                          key={chunk.chunk_id}
                          className="rounded-md border border-slate-800 bg-slate-950 p-2"
                        >
                          <p className="text-[11px] text-slate-500">
                            {chunk.filename} · chunk {chunk.chunk_index} · score{' '}
                            {chunk.score.toFixed(3)}
                          </p>
                          <p className="mt-1 line-clamp-3 whitespace-pre-wrap text-[11px] text-slate-400">
                            {chunk.content}
                          </p>
                        </div>
                      ))}
                    </div>
                  </details>
                ) : null}
              </article>
            ))}
          </div>
        </div>
      ) : null}
    </section>
  )
}