import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Check, Lock, Scale, ShieldCheck, UserPlus } from 'lucide-react'
import { StatusBanner } from '../components/StatusBanner'
import { Button, Input, PasswordInput } from '../components/ui'
import { useAuth } from '../hooks/useAuth'
import { extractErrorMessage } from '../services/api'

export function RegisterPage() {
  const { register } = useAuth()
  const navigate = useNavigate()

  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  const hasMinLen = password.length >= 8
  const hasLetter = /[A-Za-z]/.test(password)
  const hasDigit = /[0-9]/.test(password)
  const passwordsMatch = Boolean(confirmPassword) && password === confirmPassword

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')
    if (!hasMinLen) {
      setError('Password must be at least 8 characters long.')
      return
    }
    if (!hasLetter || !hasDigit) {
      setError('Password must include at least one letter and one digit.')
      return
    }
    if (password !== confirmPassword) {
      setError('Password confirmation does not match.')
      return
    }
    setSubmitting(true)
    try {
      await register({
        email: email.trim(),
        password,
        fullName: fullName.trim(),
      })
      navigate('/dashboard', { replace: true })
    } catch (err) {
      setError(extractErrorMessage(err, 'Registration failed. Please check your details.'))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="grid min-h-screen bg-[#f8fafc] lg:grid-cols-12">
      {/* Left dark navy panel */}
      <aside className="hidden flex-col justify-between bg-[#0b1120] p-10 text-slate-100 lg:col-span-5 lg:flex">
        <Link to="/" className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-600 text-white">
            <Scale className="h-4.5 w-4.5" />
          </div>
          <span className="text-base font-bold tracking-tight text-white">LexGuard AI</span>
        </Link>

        <div className="max-w-md space-y-5">
          <div className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1 text-xs font-semibold text-emerald-300">
            <Lock className="h-3.5 w-3.5" />
            <span>Isolated User Storage</span>
          </div>
          <h2 className="text-3xl font-bold tracking-tight text-white">
            Set up your evidence-backed legal review workspace.
          </h2>
          <p className="text-sm leading-relaxed text-slate-300">
            Every account gets dedicated SQL metadata, vector isolation in Qdrant, and protected
            access to generated clauses, risks, comparisons, and PDF reports.
          </p>
        </div>

        <p className="flex items-center gap-2 text-xs text-slate-400">
          <ShieldCheck className="h-4 w-4 text-emerald-400" />
          <span>API keys remain strictly server-side • Never exposed to clients</span>
        </p>
      </aside>

      {/* Right registration form */}
      <div className="flex flex-col justify-center px-4 py-10 sm:px-6 lg:col-span-7 lg:px-12">
        <div className="mx-auto w-full max-w-md">
          <Link to="/" className="mb-8 flex items-center justify-center gap-2.5 lg:hidden">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-[#0b1120] text-white">
              <Scale className="h-4.5 w-4.5 text-indigo-400" />
            </div>
            <span className="text-lg font-bold text-slate-900">LexGuard AI</span>
          </Link>

          <div className="rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
            <h1 className="text-xl font-bold tracking-tight text-slate-900">Create your account</h1>
            <p className="mt-1 text-sm text-slate-600">
              Start analyzing agreements with verifiable citations.
            </p>

            <div className="mt-4">
              <StatusBanner type="error" message={error} onDismiss={() => setError('')} />
            </div>

            <form onSubmit={handleSubmit} className="mt-6 space-y-4">
              <Input
                id="reg-name"
                label="Full Name"
                type="text"
                autoComplete="name"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="Jordan Taylor"
              />

              <Input
                id="reg-email"
                label="Email Address"
                type="email"
                required
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@company.com"
              />

              <PasswordInput
                id="reg-pass"
                label="Password"
                required
                minLength={8}
                maxLength={72}
                autoComplete="new-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="At least 8 chars, letters & digits"
              />

              {/* Live password requirement hints */}
              <div className="grid grid-cols-2 gap-1.5 rounded-lg border border-slate-100 bg-slate-50/80 p-2.5 text-[11px]">
                {[
                  { ok: hasMinLen, label: '8+ characters' },
                  { ok: hasLetter, label: 'Includes a letter' },
                  { ok: hasDigit, label: 'Includes a digit' },
                  { ok: passwordsMatch, label: 'Confirmation matches' },
                ].map((rule) => (
                  <span
                    key={rule.label}
                    className={`flex items-center gap-1.5 font-medium ${
                      rule.ok ? 'text-emerald-700' : 'text-slate-500'
                    }`}
                  >
                    <Check
                      className={`h-3 w-3 shrink-0 ${rule.ok ? 'text-emerald-600' : 'text-slate-300'}`}
                    />
                    {rule.label}
                  </span>
                ))}
              </div>

              <PasswordInput
                id="reg-confirm"
                label="Confirm Password"
                required
                autoComplete="new-password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                placeholder="Repeat password"
              />

              <Button
                type="submit"
                variant="primary"
                size="lg"
                loading={submitting}
                icon={UserPlus}
                className="w-full"
              >
                {submitting ? 'Creating Account…' : 'Create Account'}
              </Button>
            </form>

            <p className="mt-6 border-t border-slate-100 pt-5 text-center text-sm text-slate-600">
              Already registered?{' '}
              <Link to="/login" className="font-semibold text-indigo-600 hover:text-indigo-700">
                Sign in
              </Link>
            </p>
          </div>
        </div>
      </div>
    </div>
  )
}
