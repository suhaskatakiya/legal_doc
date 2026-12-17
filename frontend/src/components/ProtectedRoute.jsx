import { Navigate, useLocation } from 'react-router-dom'
import { Scale } from 'lucide-react'
import { useAuth } from '../hooks/useAuth'

export function ProtectedRoute({ children }) {
  const { isAuthenticated, initializing } = useAuth()
  const location = useLocation()

  if (initializing) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4">
        <div className="flex items-center gap-3.5 rounded-2xl border border-slate-200 bg-white px-6 py-4 shadow-sm">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-600 text-white">
            <Scale className="h-4 w-4 animate-pulse" />
          </div>
          <div>
            <p className="text-sm font-semibold text-slate-900">Verifying workspace session</p>
            <p className="text-xs text-slate-500">Checking credentials and permissions…</p>
          </div>
        </div>
      </div>
    )
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" replace state={{ from: location }} />
  }

  return children
}
