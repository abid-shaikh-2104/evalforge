import { Navigate, Outlet, useLocation } from 'react-router-dom'

import { useAuth } from '../auth/context'

export function ProtectedRoute() {
  const { token, isLoading } = useAuth()
  const location = useLocation()

  if (isLoading) {
    return (
      <div className="py-24 text-center text-sm text-slate-400">Checking your session…</div>
    )
  }

  if (token === null) {
    return <Navigate to="/login" state={{ from: location.pathname }} replace />
  }

  return <Outlet />
}
