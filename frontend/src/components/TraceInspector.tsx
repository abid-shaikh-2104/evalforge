import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'

import { getTrace, listProjectTraces } from '../services/api'
import { statusClass } from './experimentStatus'
import type { Project, TraceItem } from '../types/api'

const TERMINAL_STATUSES = new Set(['succeeded', 'failed'])

function formatTimestamp(value: string): string {
  return new Date(value).toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  })
}

export function TraceInspector({
  token,
  project,
}: {
  token: string
  project: Project
}) {
  const [kind, setKind] = useState('')
  const [selectedTraceId, setSelectedTraceId] = useState<string | null>(null)

  const tracesQuery = useQuery({
    queryKey: ['traces', token, project.id, kind],
    queryFn: () =>
      listProjectTraces(token, project.id, {
        kind: kind || undefined,
        limit: 25,
      }),
    refetchInterval: (query) => {
      const data = query.state.data
      return data?.some((trace) => !TERMINAL_STATUSES.has(trace.status))
        ? 3000
        : false
    },
  })
  const traces = tracesQuery.data ?? []

  const detailQuery = useQuery({
    queryKey: ['trace', token, selectedTraceId],
    queryFn: () => getTrace(token, selectedTraceId ?? ''),
    enabled: selectedTraceId !== null,
  })

  return (
    <section className="rounded-xl border border-slate-800 bg-slate-900/40 p-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-white">Execution traces</h2>
          <p className="mt-1 text-sm text-slate-400">
            Inspect retrieval and generation timings for queries and experiment examples.
          </p>
        </div>
        <select
          className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-indigo-500"
          value={kind}
          onChange={(event) => setKind(event.target.value)}
        >
          <option value="">All trace kinds</option>
          <option value="query">Queries</option>
          <option value="experiment_example">Experiment examples</option>
        </select>
      </div>

      {tracesQuery.isLoading ? (
        <p className="mt-4 text-sm text-slate-500">Loading traces…</p>
      ) : null}
      {!tracesQuery.isLoading && traces.length === 0 ? (
        <p className="mt-4 rounded-lg border border-dashed border-slate-700 px-4 py-6 text-center text-sm text-slate-500">
          No traces yet. Run a query or an experiment to record one.
        </p>
      ) : null}

      <div className="mt-4 max-h-80 space-y-2 overflow-y-auto pr-1">
        {traces.map((trace) => (
          <TraceRow
            key={trace.id}
            trace={trace}
            selected={trace.id === selectedTraceId}
            onSelect={() =>
              setSelectedTraceId((current) => (current === trace.id ? null : trace.id))
            }
          />
        ))}
      </div>

      {selectedTraceId ? (
        <div className="mt-4 rounded-lg border border-slate-800 bg-slate-950/60 p-4">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-white">Trace detail</h3>
            <button
              type="button"
              onClick={() => setSelectedTraceId(null)}
              className="text-xs text-slate-500 hover:text-slate-300"
            >
              Close
            </button>
          </div>
          {detailQuery.isLoading ? (
            <p className="mt-2 text-sm text-slate-500">Loading detail…</p>
          ) : null}
          {detailQuery.error ? (
            <p className="mt-2 text-sm text-rose-300">Could not load this trace.</p>
          ) : null}
          {detailQuery.data ? (
            <div className="mt-3 space-y-3">
              <p className="text-sm text-slate-300">{detailQuery.data.question}</p>
              {detailQuery.data.answer ? (
                <p className="whitespace-pre-wrap rounded-md border border-slate-800 bg-slate-950 p-2 text-xs text-slate-300">
                  {detailQuery.data.answer}
                </p>
              ) : null}
              <div className="grid grid-cols-2 gap-2 text-xs text-slate-500 sm:grid-cols-4">
                <span>Retrieval: {formatMs(detailQuery.data.retrieval_ms)}</span>
                <span>Generation: {formatMs(detailQuery.data.generation_ms)}</span>
                <span>Total: {formatMs(detailQuery.data.latency_ms)}</span>
                <span>Retries: {detailQuery.data.retry_count}</span>
              </div>

              <div>
                <p className="text-[11px] uppercase tracking-wide text-slate-500">Events</p>
                <div className="mt-2 space-y-1">
                  {detailQuery.data.events.map((event) => (
                    <div
                      key={event.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-slate-800 bg-slate-950 px-2 py-1 text-xs"
                    >
                      <span className="font-mono text-slate-300">
                        {event.sequence}. {event.name}
                      </span>
                      <span className="text-slate-500">{formatMs(event.duration_ms)}</span>
                    </div>
                  ))}
                </div>
              </div>

              {detailQuery.data.retrieved_chunks.length > 0 ? (
                <details>
                  <summary className="cursor-pointer text-xs text-slate-500">
                    Retrieved chunks ({detailQuery.data.retrieved_chunks.length})
                  </summary>
                  <div className="mt-2 space-y-1">
                    {detailQuery.data.retrieved_chunks.map((chunk) => (
                      <div
                        key={chunk.chunk_id}
                        className="rounded-md border border-slate-800 bg-slate-950 p-2"
                      >
                        <p className="text-[11px] text-slate-500">
                          {chunk.filename} · chunk {chunk.chunk_index} · score{' '}
                          {chunk.score.toFixed(3)}
                        </p>
                        <p className="mt-1 whitespace-pre-wrap text-[11px] text-slate-400">
                          {chunk.content}
                        </p>
                      </div>
                    ))}
                  </div>
                </details>
              ) : null}

              {detailQuery.data.error ? (
                <p className="text-xs text-rose-300">{detailQuery.data.error}</p>
              ) : null}
            </div>
          ) : null}
        </div>
      ) : null}
    </section>
  )
}

function TraceRow({
  trace,
  selected,
  onSelect,
}: {
  trace: TraceItem
  selected: boolean
  onSelect: () => void
}) {
  return (
    <button
      type="button"
      onClick={onSelect}
      className={[
        'block w-full rounded-lg border p-3 text-left transition-colors',
        selected
          ? 'border-indigo-500/60 bg-indigo-500/10'
          : 'border-slate-800 bg-slate-950/40 hover:border-slate-600',
      ].join(' ')}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="line-clamp-1 text-sm text-slate-200">{trace.question}</p>
        <span
          className={`rounded-full border px-2 py-0.5 text-[10px] uppercase tracking-wide ${statusClass(trace.status)}`}
        >
          {trace.status}
        </span>
      </div>
      <p className="mt-1 text-xs text-slate-500">
        {trace.kind} · {formatTimestamp(trace.created_at)} ·{' '}
        {formatMs(trace.latency_ms)}
        {trace.error ? ` · ${trace.error}` : ''}
      </p>
    </button>
  )
}

function formatMs(value: number | null): string {
  if (value === null) {
    return '—'
  }
  return value >= 1000 ? `${(value / 1000).toFixed(2)}s` : `${value.toFixed(0)}ms`
}
