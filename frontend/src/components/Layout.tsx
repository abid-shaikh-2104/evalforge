import { useQuery } from '@tanstack/react-query'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'

import { useAuth } from '../auth/context'
import { getDemoStatus } from '../services/api'
import { HealthBadge } from './HealthBadge'

const navItems = [
  { to: '/', label: 'Overview', end: true },
  { to: '/dashboard', label: 'Dashboard', end: false },
]

const navLinkClass = ({ isActive }: { isActive: boolean }) =>
  [
    'rounded-md px-3 py-2 text-sm transition-colors',
    isActive
      ? 'bg-slate-800 text-white'
      : 'text-slate-400 hover:bg-slate-900 hover:text-slate-200',
  ].join(' ')

export function Layout() {
  const { user, isDemo, logout } = useAuth()
  const navigate = useNavigate()
  const demoQuery = useQuery({
    queryKey: ['demo-status'],
    queryFn: ({ signal }) => getDemoStatus(signal),
    enabled: user === null,
    retry: false,
  })
  const registrationEnabled = demoQuery.data?.registration_enabled !== false

  function handleLogout() {
    logout()
    navigate('/')
  }

  return (
    <div className="flex min-h-screen flex-col bg-slate-950 text-slate-200">
      <header className="border-b border-slate-800/80 bg-slate-950/80 backdrop-blur">
        <div className="mx-auto flex h-16 w-full max-w-6xl items-center justify-between px-6">
          <NavLink to="/" className="flex items-center gap-2">
            <span className="grid h-8 w-8 place-items-center rounded-lg bg-indigo-500 font-bold text-white">
              E
            </span>
            <span className="text-lg font-semibold tracking-tight text-white">EvalForge</span>
          </NavLink>
          <nav className="flex items-center gap-1">
            {navItems.map((item) => (
              <NavLink key={item.to} to={item.to} end={item.end} className={navLinkClass}>
                {item.label}
              </NavLink>
            ))}
            <div className="ml-3">
              <HealthBadge />
            </div>
            <div className="ml-3 flex items-center gap-2 border-l border-slate-800 pl-3">
              {user ? (
                <>
                  {isDemo ? (
                    <span className="rounded-full border border-amber-500/40 bg-amber-500/10 px-2 py-0.5 text-[11px] font-medium uppercase tracking-wide text-amber-300">
                      Sample data
                    </span>
                  ) : null}
                  <span className="hidden max-w-[12rem] truncate text-xs text-slate-400 sm:inline">
                    {user.email}
                  </span>
                  <button
                    type="button"
                    onClick={handleLogout}
                    className="rounded-md border border-slate-700 px-3 py-1.5 text-xs text-slate-300 transition-colors hover:border-slate-500 hover:text-white"
                  >
                    {isDemo ? 'Exit demo' : 'Sign out'}
                  </button>
                </>
              ) : (
                <>
                  <NavLink to="/login" className={navLinkClass}>
                    Sign in
                  </NavLink>
                  {registrationEnabled ? (
                    <NavLink
                      to="/register"
                      className="rounded-md bg-indigo-500 px-3 py-2 text-sm font-medium text-white transition-colors hover:bg-indigo-400"
                    >
                      Create account
                    </NavLink>
                  ) : null}
                </>
              )}
            </div>
          </nav>
        </div>
      </header>

      {isDemo ? (
        <div className="border-b border-amber-500/20 bg-amber-500/5">
          <div className="mx-auto flex w-full max-w-6xl flex-wrap items-center justify-between gap-2 px-6 py-2 text-xs text-amber-200/90">
            <p>
              You are exploring <strong>sample data</strong> in read-only mode. Mutations,
              uploads, queries, and experiment launches are disabled.
            </p>
            <button
              type="button"
              onClick={handleLogout}
              className="rounded-md border border-amber-500/40 px-2.5 py-1 text-amber-200 transition-colors hover:border-amber-400 hover:text-amber-100"
            >
              Exit demo
            </button>
          </div>
        </div>
      ) : null}

      <main className="mx-auto w-full max-w-6xl flex-1 px-6 py-10">
        <Outlet />
      </main>

      <footer className="border-t border-slate-800/80 py-6 text-center text-xs text-slate-500">
        EvalForge · M8 deployment and portfolio · Evaluation and observability for RAG
        applications
      </footer>
    </div>
  )
}
