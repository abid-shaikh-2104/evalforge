import { useState } from 'react'
import type { FormEvent } from 'react'
import { useMutation } from '@tanstack/react-query'

import { ApiError, queryProject } from '../services/api'
import type { Project, QueryResponse } from '../types/api'

interface QueryPanelProps {
  token: string
  project: Project
  readOnly?: boolean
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

export function QueryPanel({ token, project, readOnly = false }: QueryPanelProps) {
  const [question, setQuestion] = useState('')
  const [result, setResult] = useState<QueryResponse | null>(null)

  const queryMutation = useMutation({
    mutationFn: (value: string) => queryProject(token, project.id, { question: value }),
    onSuccess: (response) => setResult(response),
  })

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const value = question.trim()
    if (value.length > 0) {
      queryMutation.mutate(value)
    }
  }

  return (
    <section className="rounded-xl border border-slate-800 bg-slate-900/40 p-6">
      <div>
        <h2 className="text-base font-semibold text-white">Ask the project</h2>
        <p className="mt-1 text-sm text-slate-400">
          {project.name} · answers are grounded in retrieved document chunks
        </p>
      </div>

      <form className="mt-4 space-y-2" onSubmit={handleSubmit}>
        <textarea
          className="min-h-20 w-full resize-y rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none transition-colors placeholder:text-slate-600 focus:border-indigo-500 disabled:cursor-not-allowed disabled:opacity-60"
          placeholder={
            readOnly
              ? 'Queries are disabled in the read-only demo — inspect seeded traces below.'
              : "Ask a question about this project's documents…"
          }
          maxLength={2000}
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          disabled={readOnly}
        />
        <div className="flex items-center justify-between gap-3">
          <p className="text-xs text-slate-500">
            {readOnly
              ? 'The demo includes seeded query traces so you can inspect retrieval and generation without calling a model provider.'
              : 'Uses the top matching chunks and includes sources in the response.'}
          </p>
          <button
            type="submit"
            disabled={readOnly || queryMutation.isPending || question.trim().length === 0}
            className="shrink-0 rounded-lg bg-indigo-500 px-3 py-2 text-sm font-medium text-white transition-colors hover:bg-indigo-400 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {readOnly ? 'Read-only' : queryMutation.isPending ? 'Asking…' : 'Ask'}
          </button>
        </div>
      </form>

      {errorMessage(queryMutation.error) ? (
        <p className="mt-3 text-sm text-rose-300">{errorMessage(queryMutation.error)}</p>
      ) : null}

      {result ? (
        <div className="mt-5 space-y-4">
          <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-xs uppercase tracking-wide text-slate-500">Answer</p>
              <p className="text-xs text-slate-500">
                {result.provider} · {result.model} · {result.latency_ms.toFixed(0)} ms
              </p>
            </div>
            <p className="mt-2 whitespace-pre-wrap text-sm leading-relaxed text-slate-200">
              {result.answer}
            </p>
          </div>

          <div>
            <div className="flex items-center justify-between gap-2">
              <h3 className="text-sm font-medium text-white">Sources</h3>
              <p className="text-xs text-slate-500">
                {result.chunks.length} chunk{result.chunks.length === 1 ? '' : 's'} retrieved
              </p>
            </div>
            {result.chunks.length === 0 ? (
              <p className="mt-2 rounded-lg border border-dashed border-slate-700 px-4 py-6 text-center text-sm text-slate-500">
                No indexed chunks matched this project yet. Upload and process documents first.
              </p>
            ) : (
              <div className="mt-2 max-h-80 space-y-2 overflow-y-auto pr-1">
                {result.chunks.map((chunk, index) => (
                  <article
                    key={chunk.chunk_id}
                    className="rounded-lg border border-slate-800 bg-slate-950/40 p-3"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <p className="text-xs font-medium text-slate-300">
                        [{index + 1}] {chunk.filename} · chunk {chunk.chunk_index + 1}
                      </p>
                      <p className="text-[11px] text-slate-500">
                        similarity {chunk.score.toFixed(3)}
                      </p>
                    </div>
                    <p className="mt-2 whitespace-pre-wrap text-xs leading-relaxed text-slate-400">
                      {chunk.content}
                    </p>
                  </article>
                ))}
              </div>
            )}
          </div>
        </div>
      ) : null}
    </section>
  )
}
