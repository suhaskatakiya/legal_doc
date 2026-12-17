import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { CheckCircle2, Lock, LogIn, Scale, ShieldCheck } from 'lucide-react'
import { StatusBanner } from '../components/StatusBanner'
import { Button, Input, PasswordInput } from '../components/ui'
import { useAuth } from '../hooks/useAuth'
import { extractErrorMessage } from '../services/api'

export function LoginPage() {
  const { login, authNotice, clearNotice } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const redirectTo = location.state?.from?.pathname || '/dashboard'

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')
    clearNotice()
    setSubmitting(true)
    try {
      await login({ email: email.trim(), password })
      navigate(redirectTo, { replace: true })
    } catch (err) {
      setError(extractErrorMessage(err, 'Unable to sign in. Check your email and password.'))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="grid min-h-screen bg-[#f8fafc] lg:grid-cols-12">
      {/* Left branding panel */}
      <aside className="hidden flex-col justify-between bg-[#0b1120] p-10 text-slate-100 lg:col-span-5 lg:flex">
        <Link to="/" className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-600 text-white">
            <Scale className="h-4.5 w-4.5" />
          </div>
          <span className="text-base font-bold tracking-tight text-white">LexGuard AI</span>
        </Link>

        <div className="max-w-md space-y-6">
          <div className="inline-flex items-center gap-1.5 rounded-full border border-indigo-500/30 bg-indigo-500/10 px-3 py-1 text-xs font-semibold text-indigo-300">
            <Lock className="h-3.5 w-3.5" />
            <span>Private Legal Workspace</span>
          </div>
          <h2 className="text-3xl font-bold tracking-tight text-white">
            Verifiable contract intelligence, isolated per user.
          </h2>
          <p className="text-sm leading-relaxed text-slate-300">
            Access your uploaded PDF, DOCX, and TXT agreements, multi-turn Q&amp;A history,
            clause extractions, risk screenings, and exported PDF reports.
          </p>
          <ul className="space-y-3 pt-2 text-xs text-slate-300">
            <li className="flex items-center gap-2.5">
              <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" />
              <span>Hybrid vector + BM25 search with Cross-Encoder reranking</span>
            </li>
            <li className="flex items-center gap-2.5">
              <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" />
              <span>Every claim grounded to validated chunk &amp; page citations</span>
            </li>
            <li className="flex items-center gap-2.5">
              <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" />
              <span>Per-user SQL &amp; Qdrant filtering enforced server-side</span>
            </li>
          </ul>
        </div>

        <p className="flex items-center gap-2 text-xs text-slate-400">
          <ShieldCheck className="h-4 w-4 text-emerald-400" />
          <span>Informational legal screening only • Not legal advice</span>
        </p>
      </aside>

      {/* Right auth form */}
      <div className="flex flex-col justify-center px-4 py-12 sm:px-6 lg:col-span-7 lg:px-12">
        <div className="mx-auto w-full max-w-md">
          <Link to="/" className="mb-8 flex items-center justify-center gap-2.5 lg:hidden">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-[#0b1120] text-white">
              <Scale className="h-4.5 w-4.5 text-indigo-400" />
            </div>
            <span className="text-lg font-bold text-slate-900">LexGuard AI</span>
          </Link>

          <div className="rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
            <h1 className="text-xl font-bold tracking-tight text-slate-900">
              Sign in to your workspace
            </h1>
            <p className="mt-1 text-sm text-slate-600">
              Enter your credentials to inspect documents and run analyses.
            </p>

            <div className="mt-4 space-y-3">
              <StatusBanner type="warning" message={authNotice} onDismiss={clearNotice} />
              <StatusBanner type="error" message={error} onDismiss={() => setError('')} />
            </div>

            <form onSubmit={handleSubmit} className="mt-6 space-y-4">
              <Input
                id="login-email"
                label="Email Address"
                type="email"
                required
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="attorney@firm.com"
              />

              <PasswordInput
                id="login-password"
                label="Password"
                required
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter your password"
              />

              <Button
                type="submit"
                variant="primary"
                size="lg"
                loading={submitting}
                icon={LogIn}
                className="w-full"
              >
                {submitting ? 'Signing In…' : 'Sign In'}
              </Button>
            </form>

            <p className="mt-6 border-t border-slate-100 pt-5 text-center text-sm text-slate-600">
              New to LexGuard AI?{' '}
              <Link to="/register" className="font-semibold text-indigo-600 hover:text-indigo-700">
                Create an account
              </Link>
            </p>
          </div>
        </div>
      </div>
    </div>
  )
}
