import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { KeyRound, LogOut, Save, ShieldCheck, User } from 'lucide-react'
import { LegalDisclaimer, StatusBanner } from '../components/StatusBanner'
import { useAuth } from '../hooks/useAuth'
import { authApi, extractErrorMessage, systemApi } from '../services/api'

export function SettingsPage() {
  const { user, updateProfile, logout } = useAuth()
  const navigate = useNavigate()

  const [fullName, setFullName] = useState(user?.full_name || '')
  const [savingProfile, setSavingProfile] = useState(false)
  const [profileError, setProfileError] = useState('')
  const [profileSuccess, setProfileSuccess] = useState('')

  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [changingPass, setChangingPass] = useState(false)
  const [passError, setPassError] = useState('')
  const [passSuccess, setPassSuccess] = useState('')

  const [health, setHealth] = useState(null)

  useEffect(() => {
    systemApi.health().then(setHealth).catch(() => {})
  }, [])

  const handleSaveProfile = async (e) => {
    e.preventDefault()
    setProfileError('')
    setProfileSuccess('')
    setSavingProfile(true)
    try {
      await updateProfile({ fullName: fullName.trim() })
      setProfileSuccess('Profile updated successfully.')
    } catch (err) {
      setProfileError(extractErrorMessage(err, 'Failed to update profile.'))
    } finally {
      setSavingProfile(false)
    }
  }

  const handleChangePassword = async (e) => {
    e.preventDefault()
    setPassError('')
    setPassSuccess('')
    if (newPassword !== confirmPassword) {
      setPassError('New password confirmation does not match.')
      return
    }
    setChangingPass(true)
    try {
      await authApi.changePassword({ currentPassword, newPassword })
      setCurrentPassword('')
      setNewPassword('')
      setConfirmPassword('')
      setPassSuccess('Password rotated successfully.')
    } catch (err) {
      setPassError(extractErrorMessage(err, 'Failed to change password.'))
    } finally {
      setChangingPass(false)
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">Settings & Profile</h1>
        <p className="mt-1 text-sm text-slate-600">
          Manage your account profile, rotate your password, and inspect backend service health.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        {/* Profile section */}
        <form
          onSubmit={handleSaveProfile}
          className="space-y-4 rounded-xl border border-slate-200 bg-white p-6 shadow-xs"
        >
          <div className="flex items-center gap-2">
            <User className="h-4 w-4 text-indigo-600" />
            <h2 className="text-sm font-semibold text-slate-900">User Profile</h2>
          </div>

          <StatusBanner
            type="error"
            message={profileError}
            onDismiss={() => setProfileError('')}
          />
          <StatusBanner
            type="success"
            message={profileSuccess}
            onDismiss={() => setProfileSuccess('')}
          />

          <div>
            <label className="block text-xs font-semibold text-slate-700">Email</label>
            <input
              type="text"
              disabled
              value={user?.email || ''}
              className="mt-1.5 w-full rounded-lg border border-slate-200 bg-slate-100 px-3 py-2 text-sm text-slate-600"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700">User ID</label>
            <input
              type="text"
              disabled
              value={user?.user_id || ''}
              className="mt-1.5 w-full rounded-lg border border-slate-200 bg-slate-100 px-3 py-2 font-mono text-xs text-slate-600"
            />
          </div>

          <div>
            <label htmlFor="profile-name" className="block text-xs font-semibold text-slate-700">
              Full Name
            </label>
            <input
              id="profile-name"
              type="text"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <button
            type="submit"
            disabled={savingProfile}
            className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
          >
            <Save className="h-3.5 w-3.5" />
            <span>{savingProfile ? 'Saving…' : 'Save Profile'}</span>
          </button>
        </form>

        {/* Password rotation */}
        <form
          onSubmit={handleChangePassword}
          className="space-y-4 rounded-xl border border-slate-200 bg-white p-6 shadow-xs"
        >
          <div className="flex items-center gap-2">
            <KeyRound className="h-4 w-4 text-indigo-600" />
            <h2 className="text-sm font-semibold text-slate-900">Change Password</h2>
          </div>

          <StatusBanner type="error" message={passError} onDismiss={() => setPassError('')} />
          <StatusBanner
            type="success"
            message={passSuccess}
            onDismiss={() => setPassSuccess('')}
          />

          <div>
            <label className="block text-xs font-semibold text-slate-700">Current Password</label>
            <input
              type="password"
              required
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700">New Password</label>
            <input
              type="password"
              required
              minLength={8}
              maxLength={72}
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              placeholder="At least 8 chars, letters & digits"
              className="mt-1.5 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700">
              Confirm New Password
            </label>
            <input
              type="password"
              required
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <button
            type="submit"
            disabled={changingPass}
            className="inline-flex items-center gap-2 rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-60"
          >
            <KeyRound className="h-3.5 w-3.5" />
            <span>{changingPass ? 'Updating…' : 'Update Password'}</span>
          </button>
        </form>
      </div>

      {/* Security & Backend Status */}
      <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-start gap-3">
            <ShieldCheck className="mt-0.5 h-5 w-5 text-emerald-600" />
            <div>
              <h2 className="text-sm font-semibold text-slate-900">
                Session & Backend Configuration
              </h2>
              <p className="mt-1 text-xs text-slate-600">
                JWT access tokens are kept in browser <code>sessionStorage</code> (cleared on tab
                close or sign out) and transmitted via <code>Authorization: Bearer</code> headers.
                Gemini API keys remain strictly on the backend.
              </p>
              {health && (
                <p className="mt-2 text-xs text-slate-700">
                  API Status: <strong>{health.status}</strong> • Qdrant Mode:{' '}
                  <strong>{health.qdrant_mode}</strong> • Active Model:{' '}
                  <strong>{health.gemini_model}</strong>
                </p>
              )}
            </div>
          </div>

          <button
            type="button"
            onClick={() => {
              logout('You have signed out safely.')
              navigate('/login')
            }}
            className="inline-flex items-center gap-2 rounded-lg border border-slate-300 px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-100"
          >
            <LogOut className="h-3.5 w-3.5" />
            <span>Sign Out</span>
          </button>
        </div>
      </div>

      <LegalDisclaimer />
    </div>
  )
}
