import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'

import { useAuth } from '../auth/context'
import { ApiError, getDemoStatus } from '../services/api'

const features = [
  {
    title: 'Knowledge bases',
    body: 'Inspect seeded PDF and TXT documents broken into retrievable chunks.',
  },
  {
    title: 'RAG queries',
    body: 'Read grounded answers with the exact retrieved context and similarity scores.',
  },
  {
    title: 'Evaluation',
    body: 'Explore context precision, recall, faithfulness, and answer-quality metrics.',
  },
  {
    title: 'Experiments',
    body: 'Compare repeatable runs, metric deltas, and execution timelines.',
  },
  {
    title: 'Traces',
    body: 'Open every query and experiment example to see retrieval and generation events.',
  },
  {
    title: 'Observability',
    body: 'Track queue, worker, and provider behaviour without leaking prompts or secrets.',
  },
]

export function Landing() {
  const { startDemo } = useAuth()
  const navigate = useNavigate()
  const [demoError, setDemoError] = useState<string | null>(null)
  const [starting, setStarting] = useState(false)

  const demoQuery = useQuery({
    queryKey: ['demo-status'],
    queryFn: ({ signal }) => getDemoStatus(signal),
    retry: false,
  })
  const demo = demoQuery.data
  const demoAvailable = demo?.enabled === true && demo.seeded === true

  async function handleStartDemo() {
    setStarting(true)
    setDemoError(null)
    try {
      await startDemo()
      navigate('/dashboard')
    } catch (error) {
      setDemoError(
        error instanceof ApiError ? error.message : 'Unable to open the demo right now.',
      )
    } finally {
      setStarting(false)
    }
  }

  return (
    <div className="space-y-16">
      <section className="max-w-3xl">
        <p className="mb-4 inline-flex rounded-full border border-indigo-500/30 bg-indigo-500/10 px-3 py-1 text-xs font-medium text-indigo-300">
          M8 · Public read-only demo
        </p>
        <h1 className="text-4xl font-semibold tracking-tight text-white sm:text-5xl">
          Evaluation and observability for RAG applications
        </h1>
        <p className="mt-5 text-lg leading-relaxed text-slate-400">
          EvalForge helps developers evaluate, compare, and debug retrieval-augmented
          generation pipelines. Ingest knowledge, build datasets, run experiments, and
          inspect every trace.
        </p>

        <div className="mt-8 rounded-xl border border-slate-800 bg-slate-900/40 p-5">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <h2 className="text-base font-semibold text-white">Explore the seeded demo</h2>
              <p className="mt-1 max-w-xl text-sm leading-relaxed text-slate-400">
                {demo?.message ??
                  'Open a sample support project with indexed documents, evaluation datasets, completed experiments, comparisons, and traces. No account, AI key, or setup required.'}
              </p>
              {demo?.seeded ? (
                <p className="mt-2 text-xs text-amber-300/90">
                  Sample data is clearly labelled and read-only. Queries and experiments are
                  disabled for anonymous visitors.
                </p>
              ) : null}
            </div>
            <button
              type="button"
              onClick={handleStartDemo}
              disabled={starting || demoQuery.isLoading || !demoAvailable}
              className="shrink-0 rounded-lg bg-indigo-500 px-5 py-2.5 text-sm font-medium text-white transition-colors hover:bg-indigo-400 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {starting
                ? 'Opening demo…'
                : demoAvailable
                  ? 'Explore the demo'
                  : demoQuery.isLoading
                    ? 'Checking demo…'
                    : 'Demo unavailable'}
            </button>
          </div>
          {demoError ? <p className="mt-3 text-sm text-rose-300">{demoError}</p> : null}
        </div>

        <div className="mt-4 flex flex-wrap gap-3">
          {demo?.registration_enabled === false ? (
            <p className="text-xs text-slate-500">
              Account creation is closed on this deployment; the seeded demo remains
              available.
            </p>
          ) : (
            <Link
              to="/register"
              className="rounded-lg border border-slate-700 px-5 py-2.5 text-sm font-medium text-slate-300 transition-colors hover:border-slate-500 hover:text-white"
            >
              Create a private account
            </Link>
          )}
          <Link
            to="/login"
            className="rounded-lg border border-slate-700 px-5 py-2.5 text-sm font-medium text-slate-300 transition-colors hover:border-slate-500 hover:text-white"
          >
            Sign in
          </Link>
        </div>
      </section>

      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {features.map((feature) => (
          <div
            key={feature.title}
            className="rounded-xl border border-slate-800 bg-slate-900/40 p-6"
          >
            <h2 className="text-base font-semibold text-white">{feature.title}</h2>
            <p className="mt-2 text-sm leading-relaxed text-slate-400">{feature.body}</p>
          </div>
        ))}
      </section>
    </div>
  )
}
