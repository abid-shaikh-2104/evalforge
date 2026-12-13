import {
  executionStatusBarClass,
  executionStatusLabel,
  statusClass,
} from './experimentStatus'

interface ExecutionTimelineProps {
  startedAt: string | null
  finishedAt: string | null
  status: string
}

function formatTimestamp(value: string): string {
  return new Date(value).toLocaleString()
}

export function ExecutionTimeline({ startedAt, finishedAt, status }: ExecutionTimelineProps) {
  const startMs = startedAt ? Date.parse(startedAt) : Number.NaN
  const finishMs = finishedAt ? Date.parse(finishedAt) : Number.NaN
  const durationSeconds =
    Number.isFinite(startMs) && Number.isFinite(finishMs)
      ? Math.max(0, (finishMs - startMs) / 1000)
      : null
  const widthPercent = finishedAt ? 100 : startedAt ? 60 : 0

  return (
    <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-4">
      <details>
        <summary className="flex cursor-pointer items-center gap-2 text-sm font-medium text-white">
          Execution timeline
        </summary>

        <div className="mt-3 space-y-3">
          <div className="flex flex-wrap items-center gap-3">
            <span
              className={`rounded-full border px-2 py-0.5 text-[10px] uppercase tracking-wide ${statusClass(status)}`}
            >
              {executionStatusLabel(status)}
            </span>
            {durationSeconds !== null ? (
              <span className="text-xs text-slate-400">
                {durationSeconds.toFixed(1)}s total
              </span>
            ) : null}
          </div>

          <div className="relative h-2 overflow-hidden rounded-full bg-slate-800/50">
            <div
              className={`h-full ${executionStatusBarClass(status)}`}
              style={{ width: `${widthPercent}%` }}
            />
          </div>

          <div className="grid gap-1 text-xs text-slate-500">
            {startedAt ? <span>Started: {formatTimestamp(startedAt)}</span> : null}
            {finishedAt ? <span>Finished: {formatTimestamp(finishedAt)}</span> : null}
            {!startedAt ? <span>Waiting for a worker to pick up this experiment.</span> : null}
          </div>
        </div>
      </details>
    </div>
  )
}
