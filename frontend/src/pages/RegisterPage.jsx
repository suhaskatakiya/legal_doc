import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Check, Lock, ShieldCheck, UserPlus } from 'lucide-react'
import { BrandMark } from '../components/BrandLogo'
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
    <div className="grid min-h-screen bg-[#f8fafd] lg:grid-cols-12">
      {/* Left Gemini studio panel */}
      <aside className="hidden flex-col justify-between border-r border-[#e1e6ef] bg-[#f0f4f9] p-10 text-[#1f1f1f] lg:col-span-5 lg:flex">
        <Link to="/" className="flex items-center gap-2.5">
          <BrandMark size="md" />
          <span className="text-[17px] font-bold tracking-tight text-[#1f1f1f]">Legal Assistance AI</span>
        </Link>

        <div className="max-w-md space-y-5">
          <div className="inline-flex items-center gap-2 rounded-full border border-emerald-300 bg-emerald-50 px-3.5 py-1.5 text-[13.5px] font-semibold text-emerald-800">
            <Lock className="h-4 w-4" />
            <span>Isolated User Storage</span>
          </div>
          <h2 className="text-[32px] leading-tight font-bold tracking-tight text-[#1f1f1f]">
            Set up your evidence-backed{' '}
            <span className="gemini-gradient-text">legal review workspace.</span>
          </h2>
          <p className="text-[15.5px] leading-relaxed text-[#444746]">
            Every account gets dedicated SQL metadata, vector isolation in Qdrant, and protected
            access to generated clauses, risks, comparisons, and PDF reports.
          </p>
        </div>

        <p className="flex items-center gap-2 text-[13.5px] text-[#5f6368]">
          <ShieldCheck className="h-4 w-4 text-emerald-600" />
          <span>API keys remain strictly server-side • Never exposed to clients</span>
        </p>
      </aside>

      {/* Right registration form */}
      <div className="flex flex-col justify-center bg-white px-4 py-10 sm:px-6 lg:col-span-7 lg:px-12">
        <div className="mx-auto w-full max-w-md">
          <Link to="/" className="mb-8 flex items-center justify-center gap-2.5 lg:hidden">
            <BrandMark size="md" />
            <span className="text-lg font-bold text-[#1f1f1f]">Legal Assistance AI</span>
          </Link>

          <div className="rounded-3xl border border-[#e1e6ef] bg-white p-8 shadow-[var(--shadow-card)] sm:p-9">
            <h1 className="text-[28px] font-bold tracking-tight text-[#1f1f1f]">Create your account</h1>
            <p className="mt-1.5 text-[15.5px] text-[#5f6368]">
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
              <div className="grid grid-cols-2 gap-2 rounded-lg border border-slate-100 bg-slate-50/80 p-3 text-[13px]">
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

            <p className="mt-6 border-t border-slate-100 pt-5 text-center text-[15px] text-slate-600">
              Already registered?{' '}
              <Link to="/login" className="font-semibold text-[#0b57d0] hover:underline">
                Sign in
              </Link>
            </p>
          </div>
        </div>
      </div>
    </div>
  )
}
