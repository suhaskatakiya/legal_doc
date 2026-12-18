import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { KeyRound, LogOut, Save, ShieldCheck, User } from 'lucide-react'
import { LegalDisclaimer, StatusBanner } from '../components/StatusBanner'
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  Input,
  PageHeader,
  PasswordInput,
  Tabs,
} from '../components/ui'
import { useAuth } from '../hooks/useAuth'
import { useToast } from '../hooks/useToast'
import { authApi, extractErrorMessage, systemApi } from '../services/api'

export function SettingsPage() {
  const { user, updateProfile, logout } = useAuth()
  const toast = useToast()
  const navigate = useNavigate()

  const [activeTab, setActiveTab] = useState('account')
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
      const msg = 'Profile updated successfully.'
      setProfileSuccess(msg)
      toast.success(msg)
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
      const msg = 'Password rotated successfully.'
      setPassSuccess(msg)
      toast.success(msg)
    } catch (err) {
      setPassError(extractErrorMessage(err, 'Failed to change password.'))
    } finally {
      setChangingPass(false)
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Settings & Profile"
        description="Manage your account profile, rotate your password, and inspect backend service health."
        actions={
          <Tabs
            activeTab={activeTab}
            onChange={setActiveTab}
            tabs={[
              { id: 'account', label: 'Account & Security', icon: User },
              { id: 'session', label: 'Backend & Session', icon: ShieldCheck },
            ]}
          />
        }
      />

      {activeTab === 'account' && (
        <div className="grid gap-6 lg:grid-cols-2">
          {/* Profile card */}
          <Card>
            <CardHeader
              title="User Profile"
              subtitle="Workspace account identity and display details"
            />
            <CardContent>
              <form onSubmit={handleSaveProfile} className="space-y-4">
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

                <Input
                  id="profile-email"
                  label="Email"
                  type="text"
                  disabled
                  value={user?.email || ''}
                />

                <Input
                  id="profile-id"
                  label="User ID"
                  type="text"
                  disabled
                  value={user?.user_id || ''}
                  inputClassName="font-mono text-[14px]"
                />

                <Input
                  id="profile-name"
                  label="Full Name"
                  type="text"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                />

                <Button
                  type="submit"
                  variant="primary"
                  size="sm"
                  loading={savingProfile}
                  icon={Save}
                >
                  {savingProfile ? 'Saving…' : 'Save Profile'}
                </Button>
              </form>
            </CardContent>
          </Card>

          {/* Password rotation card */}
          <Card>
            <CardHeader
              title="Change Password"
              subtitle="Rotate your credentials with bcrypt password hashing"
            />
            <CardContent>
              <form onSubmit={handleChangePassword} className="space-y-4">
                <StatusBanner
                  type="error"
                  message={passError}
                  onDismiss={() => setPassError('')}
                />
                <StatusBanner
                  type="success"
                  message={passSuccess}
                  onDismiss={() => setPassSuccess('')}
                />

                <PasswordInput
                  id="settings-current-pass"
                  label="Current Password"
                  required
                  value={currentPassword}
                  onChange={(e) => setCurrentPassword(e.target.value)}
                />

                <PasswordInput
                  id="settings-new-pass"
                  label="New Password"
                  required
                  minLength={8}
                  maxLength={72}
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  placeholder="At least 8 chars, letters & digits"
                />

                <PasswordInput
                  id="settings-confirm-pass"
                  label="Confirm New Password"
                  required
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                />

                <Button
                  type="submit"
                  variant="dark"
                  size="sm"
                  loading={changingPass}
                  icon={KeyRound}
                >
                  {changingPass ? 'Updating…' : 'Update Password'}
                </Button>
              </form>
            </CardContent>
          </Card>
        </div>
      )}

      {/* Session & Backend Diagnostics — visible across tabs so Sign Out & status remain accessible */}
      <Card>
        <CardHeader
          title="Session & Backend Configuration"
          subtitle="Token lifecycle, environment isolation, and live API health"
          action={
            health && (
              <Badge tone="emerald" dot>
                API {health.status}
              </Badge>
            )
          }
        />
        <CardContent className="flex flex-wrap items-center justify-between gap-4">
          <div className="max-w-2xl space-y-2.5 text-[14.5px] text-slate-600">
            <p className="leading-relaxed">
              JWT access tokens are stored in browser <code className="font-mono text-[13.5px]">sessionStorage</code> (cleared on tab
              close or sign out) and transmitted via <code className="font-mono text-[13.5px]">Authorization: Bearer</code> headers.
              Gemini API keys remain strictly on the backend.
            </p>
            {health && (
              <div className="flex flex-wrap gap-3 pt-1 text-slate-700">
                <span>
                  Vector Store: <strong>{health.qdrant_mode}</strong>
                </span>
                <span>•</span>
                <span>
                  Model: <code className="font-mono text-[13.5px]">{health.gemini_model}</code>
                </span>
                <span>•</span>
                <span>
                  Gemini Key:{' '}
                  <strong>{health.gemini_configured ? 'Configured' : 'Missing'}</strong>
                </span>
              </div>
            )}
          </div>

          <Button
            variant="secondary"
            size="sm"
            icon={LogOut}
            onClick={() => {
              logout('You have signed out safely.')
              navigate('/login')
            }}
          >
            Sign Out
          </Button>
        </CardContent>
      </Card>

      <LegalDisclaimer />
    </div>
  )
}
