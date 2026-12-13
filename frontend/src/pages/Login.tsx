import { useState } from 'react'
import type { FormEvent } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, useLocation, useNavigate } from 'react-router-dom'

import { useAuth } from '../auth/context'
import { ApiError, getDemoStatus } from '../services/api'

interface LocationState {
  from?: string
}

const inputClass =
  'mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none transition-colors placeholder:text-slate-600 focus:border-indigo-500'

export function Login() {
  const { login, startDemo } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [startingDemo, setStartingDemo] = useState(false)

  const demoQuery = useQuery({
    queryKey: ['demo-status'],
    queryFn: ({ signal }) => getDemoStatus(signal),
    retry: false,
  })
  const demo = demoQuery.data
  const demoAvailable = demo?.enabled === true && demo.seeded === true
  const registrationEnabled = demo?.registration_enabled !== false

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSubmitting(true)
    setError(null)
    try {
      await login(email, password)
      const state = location.state as LocationState | null
      navigate(state?.from ?? '/dashboard', { replace: true })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to sign in')
    } finally {
      setSubmitting(false)
    }
  }

  async function handleDemo() {
    setStartingDemo(true)
    setError(null)
    try {
      await startDemo()
      navigate('/dashboard', { replace: true })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to open the demo')
    } finally {
      setStartingDemo(false)
    }
  }

  return (
    <div className="mx-auto max-w-md py-10">
      <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-8">
        <h1 className="text-2xl font-semibold text-white">Sign in</h1>
        <p className="mt-2 text-sm text-slate-400">
          Welcome back. Continue to your workspaces and projects.
        </p>

        <form className="mt-6 space-y-4" onSubmit={handleSubmit}>
          <label className="block text-sm font-medium text-slate-300">
            Email
            <input
              className={inputClass}
              type="email"
              autoComplete="email"
              required
              value={email}
              onChange={(event) => setEmail(event.target.value)}
            />
          </label>

          <label className="block text-sm font-medium text-slate-300">
            Password
            <input
              className={inputClass}
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
          </label>

          {error ? (
            <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-sm text-rose-300">
              {error}
            </p>
          ) : null}

          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-lg bg-indigo-500 px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-indigo-400 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {submitting ? 'Signing in…' : 'Sign in'}
          </button>
        </form>

        <p className="mt-6 text-center text-sm text-slate-400">
          {registrationEnabled ? (
            <>
              No account yet?{' '}
              <Link
                to="/register"
                className="font-medium text-indigo-400 hover:text-indigo-300"
              >
                Create one
              </Link>
            </>
          ) : (
            'Account creation is closed on this deployment.'
          )}
        </p>

        <div className="mt-6 border-t border-slate-800 pt-6 text-center">
          {demoAvailable ? (
            <>
              <button
                type="button"
                onClick={handleDemo}
                disabled={startingDemo}
                className="w-full rounded-lg border border-amber-500/40 bg-amber-500/10 px-4 py-2.5 text-sm font-medium text-amber-200 transition-colors hover:border-amber-400 hover:text-amber-100 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {startingDemo ? 'Opening demo…' : 'Explore the read-only sample data'}
              </button>
              <p className="mt-2 text-xs text-slate-500">
                No account or API key required. Sample data is clearly labelled.
              </p>
            </>
          ) : (
            <p className="text-xs text-slate-500">
              {demoQuery.isLoading
                ? 'Checking demo availability…'
                : 'The public demo is not available on this deployment.'}
            </p>
          )}
        </div>
      </div>
    </div>
  )
}
