import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Activity,
  ArrowRight,
  CheckCircle2,
  FileDown,
  FileText,
  GitCompare,
  MessageSquareText,
  RefreshCw,
  ShieldAlert,
  UploadCloud,
} from 'lucide-react'
import { LegalDisclaimer, StatusBanner } from '../components/StatusBanner'
import { useAuth } from '../hooks/useAuth'
import {
  chatApi,
  comparisonsApi,
  documentsApi,
  extractErrorMessage,
  reportsApi,
  systemApi,
} from '../services/api'

export function DashboardPage() {
  const { user } = useAuth()
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [stats, setStats] = useState({
    documents: [],
    jobs: [],
    conversations: [],
    comparisons: [],
    reports: [],
    health: null,
  })

  const loadDashboard = async () => {
    setLoading(true)
    setError('')
    try {
      const [docsRes, jobsRes, convsRes, cmpsRes, repsRes, healthRes] = await Promise.all([
        documentsApi.list(),
        documentsApi.listJobs(),
        chatApi.listConversations(),
        comparisonsApi.list(),
        reportsApi.list(),
        systemApi.health().catch(() => null),
      ])
      setStats({
        documents: docsRes.documents || [],
        jobs: jobsRes.jobs || [],
        conversations: convsRes.conversations || [],
        comparisons: cmpsRes.comparisons || [],
        reports: repsRes.reports || [],
        health: healthRes,
      })
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load workspace dashboard.'))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    let active = true
    Promise.all([
      documentsApi.list(),
      documentsApi.listJobs(),
      chatApi.listConversations(),
      comparisonsApi.list(),
      reportsApi.list(),
      systemApi.health().catch(() => null),
    ])
      .then(([docsRes, jobsRes, convsRes, cmpsRes, repsRes, healthRes]) => {
        if (!active) return
        setStats({
          documents: docsRes.documents || [],
          jobs: jobsRes.jobs || [],
          conversations: convsRes.conversations || [],
          comparisons: cmpsRes.comparisons || [],
          reports: repsRes.reports || [],
          health: healthRes,
        })
      })
      .catch((err) => {
        if (active) setError(extractErrorMessage(err, 'Failed to load workspace dashboard.'))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [])

  const cards = [
    {
      label: 'Uploaded Documents',
      value: stats.documents.length,
      icon: FileText,
      to: '/documents',
      color: 'text-indigo-600 bg-indigo-50',
    },
    {
      label: 'Chat Conversations',
      value: stats.conversations.length,
      icon: MessageSquareText,
      to: '/chat',
      color: 'text-sky-600 bg-sky-50',
    },
    {
      label: 'Contract Comparisons',
      value: stats.comparisons.length,
      icon: GitCompare,
      to: '/comparisons',
      color: 'text-amber-600 bg-amber-50',
    },
    {
      label: 'PDF Reports',
      value: stats.reports.length,
      icon: FileDown,
      to: '/reports',
      color: 'text-emerald-600 bg-emerald-50',
    },
  ]

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Welcome back{user?.full_name ? `, ${user.full_name}` : ''}
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Overview of your legal documents, ingestion jobs, analyses, and downloadable reports.
          </p>
        </div>
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={loadDashboard}
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-60"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>Refresh</span>
          </button>
          <Link
            to="/upload"
            className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
          >
            <UploadCloud className="h-4 w-4" />
            <span>Upload Contract</span>
          </Link>
        </div>
      </div>

      <StatusBanner type="error" message={error} onDismiss={() => setError('')} />

      {stats.health && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-4 py-3 text-xs">
          <div className="flex items-center gap-2 text-slate-700">
            <CheckCircle2 className="h-4 w-4 text-emerald-600" />
            <span>
              Backend <strong>{stats.health.status}</strong> • Qdrant:{' '}
              <strong>{stats.health.qdrant_mode}</strong> • Model:{' '}
              <strong>{stats.health.gemini_model}</strong>
            </span>
          </div>
          <span
            className={`rounded-full px-2.5 py-0.5 font-semibold ${
              stats.health.gemini_configured
                ? 'bg-emerald-50 text-emerald-700'
                : 'bg-amber-50 text-amber-700'
            }`}
          >
            {stats.health.gemini_configured ? 'Gemini Key Configured' : 'Gemini Key Missing'}
          </span>
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {cards.map(({ label, value, icon: Icon, to, color }) => (
          <Link
            key={label}
            to={to}
            className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs transition hover:border-indigo-200 hover:shadow-sm"
          >
            <div className="flex items-center justify-between">
              <div className={`flex h-10 w-10 items-center justify-center rounded-lg ${color}`}>
                <Icon className="h-5 w-5" />
              </div>
              <ArrowRight className="h-4 w-4 text-slate-400" />
            </div>
            <p className="mt-4 text-2xl font-bold text-slate-900">{loading ? '—' : value}</p>
            <p className="mt-0.5 text-xs font-medium text-slate-600">{label}</p>
          </Link>
        ))}
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">Recent Documents</h2>
            <Link to="/documents" className="text-xs font-semibold text-indigo-600 hover:underline">
              View All
            </Link>
          </div>
          {loading ? (
            <p className="text-sm text-slate-500">Loading documents…</p>
          ) : stats.documents.length === 0 ? (
            <div className="rounded-lg border border-dashed border-slate-200 p-6 text-center">
              <p className="text-sm text-slate-600">No documents uploaded yet.</p>
              <Link
                to="/upload"
                className="mt-2 inline-block text-xs font-semibold text-indigo-600 hover:underline"
              >
                Upload your first PDF, DOCX, or TXT contract
              </Link>
            </div>
          ) : (
            <ul className="divide-y divide-slate-100">
              {stats.documents.slice(0, 5).map((doc) => (
                <li key={doc.document_id} className="flex items-center justify-between py-3">
                  <div className="min-w-0">
                    <Link
                      to={`/documents/${doc.document_id}`}
                      className="block truncate text-sm font-medium text-slate-900 hover:text-indigo-600"
                    >
                      {doc.filename}
                    </Link>
                    <p className="text-xs text-slate-500">
                      {doc.file_type.toUpperCase()} • {doc.total_chunks} chunks •{' '}
                      {doc.has_reliable_pagination ? `${doc.total_pages} pages` : 'Paragraph-indexed'}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <Link
                      to={`/analysis/risks?doc=${doc.document_id}`}
                      className="rounded-md bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-200"
                    >
                      Risks
                    </Link>
                    <Link
                      to={`/chat?doc=${doc.document_id}`}
                      className="rounded-md bg-indigo-50 px-2.5 py-1 text-xs font-medium text-indigo-700 hover:bg-indigo-100"
                    >
                      Chat
                    </Link>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">Recent Processing Jobs</h2>
            <Link to="/jobs" className="text-xs font-semibold text-indigo-600 hover:underline">
              All Jobs
            </Link>
          </div>
          {loading ? (
            <p className="text-sm text-slate-500">Loading jobs…</p>
          ) : stats.jobs.length === 0 ? (
            <div className="rounded-lg border border-dashed border-slate-200 p-6 text-center text-sm text-slate-600">
              Processing job statuses appear here whenever documents are uploaded.
            </div>
          ) : (
            <ul className="divide-y divide-slate-100">
              {stats.jobs.slice(0, 5).map((job) => (
                <li key={job.job_id} className="flex items-center justify-between py-3">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-slate-900">{job.filename}</p>
                    <p className="text-xs text-slate-500">
                      Stage: {job.stage} ({job.progress_percent}%)
                    </p>
                  </div>
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                      job.status === 'completed'
                        ? 'bg-emerald-50 text-emerald-700'
                        : job.status === 'failed'
                          ? 'bg-rose-50 text-rose-700'
                          : 'bg-amber-50 text-amber-700'
                    }`}
                  >
                    {job.status}
                  </span>
                </li>
              ))}
            </ul>
          )}

          <div className="mt-5 grid grid-cols-2 gap-3 border-t border-slate-100 pt-4">
            <Link
              to="/analysis/risks"
              className="flex items-center gap-2 rounded-lg border border-slate-200 p-3 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              <ShieldAlert className="h-4 w-4 text-amber-600" />
              <span>Run Risk Screening</span>
            </Link>
            <Link
              to="/comparisons"
              className="flex items-center gap-2 rounded-lg border border-slate-200 p-3 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              <Activity className="h-4 w-4 text-indigo-600" />
              <span>Compare Two Contracts</span>
            </Link>
          </div>
        </div>
      </div>

      <LegalDisclaimer />
    </div>
  )
}
