import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { CheckCircle2, Lock, LogIn, ShieldCheck } from 'lucide-react'
import { BrandMark } from '../components/BrandLogo'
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
    <div className="grid min-h-screen bg-[#f8fafd] lg:grid-cols-12">
      {/* Left Gemini studio panel */}
      <aside className="hidden flex-col justify-between border-r border-[#e1e6ef] bg-[#f0f4f9] p-10 text-[#1f1f1f] lg:col-span-5 lg:flex">
        <Link to="/" className="flex items-center gap-2.5">
          <BrandMark size="md" />
          <span className="text-[17px] font-bold tracking-tight text-[#1f1f1f]">Legal Assistance AI</span>
        </Link>

        <div className="max-w-md space-y-6">
          <div className="inline-flex items-center gap-2 rounded-full border border-[#d3e3fd] bg-white px-3.5 py-1.5 text-[13.5px] font-semibold text-[#0b57d0]">
            <Lock className="h-4 w-4" />
            <span>Private Legal Workspace</span>
          </div>
          <h2 className="text-[32px] leading-tight font-bold tracking-tight text-[#1f1f1f]">
            Verifiable contract intelligence,{' '}
            <span className="gemini-gradient-text">isolated per user.</span>
          </h2>
          <p className="text-[15.5px] leading-relaxed text-[#444746]">
            Access your uploaded PDF, DOCX, and TXT agreements, multi-turn Q&amp;A history,
            clause extractions, risk screenings, and exported PDF reports.
          </p>
          <ul className="space-y-3.5 pt-2 text-[14.5px] text-[#444746]">
            <li className="flex items-center gap-3">
              <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
              <span>Hybrid vector + BM25 search with Cross-Encoder reranking</span>
            </li>
            <li className="flex items-center gap-3">
              <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
              <span>Every claim grounded to validated chunk &amp; page citations</span>
            </li>
            <li className="flex items-center gap-3">
              <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
              <span>Per-user SQL &amp; Qdrant filtering enforced server-side</span>
            </li>
          </ul>
        </div>

        <p className="flex items-center gap-2 text-[13.5px] text-[#5f6368]">
          <ShieldCheck className="h-4 w-4 text-emerald-600" />
          <span>Informational legal screening only • Not legal advice</span>
        </p>
      </aside>

      {/* Right auth form */}
      <div className="flex flex-col justify-center bg-white px-4 py-12 sm:px-6 lg:col-span-7 lg:px-12">
        <div className="mx-auto w-full max-w-md">
          <Link to="/" className="mb-8 flex items-center justify-center gap-2.5 lg:hidden">
            <BrandMark size="md" />
            <span className="text-lg font-bold text-[#1f1f1f]">Legal Assistance AI</span>
          </Link>

          <div className="rounded-3xl border border-[#e1e6ef] bg-white p-8 shadow-[var(--shadow-card)] sm:p-9">
            <h1 className="text-[28px] font-bold tracking-tight text-[#1f1f1f]">
              Sign in to your workspace
            </h1>
            <p className="mt-1.5 text-[15.5px] text-[#5f6368]">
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

            <p className="mt-6 border-t border-slate-100 pt-5 text-center text-[15px] text-slate-600">
              New to Legal Assistance AI?{' '}
              <Link to="/register" className="font-semibold text-[#0b57d0] hover:underline">
                Create an account
              </Link>
            </p>
          </div>
        </div>
      </div>
    </div>
  )
}
