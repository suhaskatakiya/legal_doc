import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Activity,
  CheckCircle2,
  FileCheck2,
  FileDown,
  FileText,
  GitCompare,
  MessageSquareText,
  RefreshCw,
  ShieldAlert,
  UploadCloud,
} from 'lucide-react'
import { LegalDisclaimer, StatusBanner } from '../components/StatusBanner'
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardGridSkeleton,
  CardHeader,
  EmptyState,
  FileTypeBadge,
  PageHeader,
  StatCard,
  StatusBadge,
} from '../components/ui'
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

  const fetchAll = async () => {
    const [docsRes, jobsRes, convsRes, cmpsRes, repsRes, healthRes] = await Promise.all([
      documentsApi.list(),
      documentsApi.listJobs(),
      chatApi.listConversations(),
      comparisonsApi.list(),
      reportsApi.list(),
      systemApi.health().catch(() => null),
    ])
    return {
      documents: docsRes.documents || [],
      jobs: jobsRes.jobs || [],
      conversations: convsRes.conversations || [],
      comparisons: cmpsRes.comparisons || [],
      reports: repsRes.reports || [],
      health: healthRes,
    }
  }

  const loadDashboard = async () => {
    setLoading(true)
    setError('')
    try {
      setStats(await fetchAll())
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load workspace dashboard.'))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    let active = true
    fetchAll()
      .then((next) => {
        if (active) setStats(next)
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

  const completedJobsCount = stats.jobs.filter((j) => j.status === 'completed').length

  return (
    <div className="space-y-6">
      <PageHeader
        title={`Welcome back${user?.full_name ? `, ${user.full_name}` : ''}`}
        description="Overview of your legal documents, indexing jobs, AI conversations, comparisons, and PDF reports."
        actions={
          <>
            <Button
              variant="secondary"
              size="sm"
              icon={RefreshCw}
              loading={loading}
              onClick={loadDashboard}
            >
              Refresh
            </Button>
            <Link to="/upload">
              <Button variant="primary" size="sm" icon={UploadCloud}>
                Upload Contract
              </Button>
            </Link>
          </>
        }
      />

      <StatusBanner type="error" message={error} onDismiss={() => setError('')} />

      {/* Live backend health bar */}
      {stats.health && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#e1e6ef] bg-[#f8fafd] px-5 py-3.5 text-[14.5px]">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-slate-600">
            <span className="inline-flex items-center gap-2 font-medium text-slate-800">
              <CheckCircle2 className="h-4 w-4 text-emerald-600" />
              Backend <strong className="capitalize">{stats.health.status}</strong>
            </span>
            <span className="text-slate-300">•</span>
            <span>
              Vector Store: <strong className="text-slate-800">{stats.health.qdrant_mode}</strong>
            </span>
            <span className="text-slate-300">•</span>
            <span>
              Model:{' '}
              <code className="rounded bg-slate-100 px-2 py-0.5 font-mono text-[13.5px] text-slate-800">
                {stats.health.gemini_model}
              </code>
            </span>
          </div>
          <Badge tone={stats.health.gemini_configured ? 'emerald' : 'amber'} dot>
            {stats.health.gemini_configured ? 'Gemini Key Configured' : 'Gemini Key Missing'}
          </Badge>
        </div>
      )}

      {/* KPI Stat Cards */}
      {loading ? (
        <CardGridSkeleton count={4} />
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <StatCard
            label="Uploaded Documents"
            value={stats.documents.length}
            sublabel={`${completedJobsCount}/${stats.jobs.length} indexing jobs completed`}
            icon={FileText}
            to="/documents"
            tone="indigo"
          />
          <StatCard
            label="Chat Conversations"
            value={stats.conversations.length}
            sublabel="Multi-turn evidence-cited threads"
            icon={MessageSquareText}
            to="/chat"
            tone="sky"
          />
          <StatCard
            label="Contract Comparisons"
            value={stats.comparisons.length}
            sublabel="Side-by-side clause diffs"
            icon={GitCompare}
            to="/comparisons"
            tone="amber"
          />
          <StatCard
            label="PDF Reports"
            value={stats.reports.length}
            sublabel="Exported legal dossiers"
            icon={FileDown}
            to="/reports"
            tone="emerald"
          />
        </div>
      )}

      {/* Quick Launch Strip */}
      <Card>
        <CardContent className="flex flex-wrap items-center justify-between gap-3 py-4">
          <span className="text-[13.5px] font-semibold tracking-wide text-slate-500 uppercase">
            Quick Actions
          </span>
          <div className="flex flex-wrap items-center gap-2.5">
            <Link to="/chat">
              <Button variant="subtle" size="sm" icon={MessageSquareText}>
                Ask AI Question
              </Button>
            </Link>
            <Link to="/analysis/clauses">
              <Button variant="secondary" size="sm" icon={FileCheck2}>
                Extract Clauses
              </Button>
            </Link>
            <Link to="/analysis/risks">
              <Button variant="secondary" size="sm" icon={ShieldAlert}>
                Run Risk Screening
              </Button>
            </Link>
            <Link to="/comparisons">
              <Button variant="secondary" size="sm" icon={GitCompare}>
                Compare Two Contracts
              </Button>
            </Link>
            <Link to="/reports">
              <Button variant="secondary" size="sm" icon={FileDown}>
                Generate PDF Report
              </Button>
            </Link>
          </div>
        </CardContent>
      </Card>

      {/* Main 2x2 Activity Grid */}
      <div className="grid gap-6 lg:grid-cols-2">
        {/* Recent Documents */}
        <Card>
          <CardHeader
            title="Recent Documents"
            subtitle="Ready for Q&A, clause extraction, and risk screening"
            action={
              <Link to="/documents" className="text-[14px] font-semibold text-[#0b57d0] hover:underline">
                View All
              </Link>
            }
          />
          <CardContent>
            {loading ? (
              <p className="py-6 text-center text-[15px] text-slate-500">Loading documents…</p>
            ) : stats.documents.length === 0 ? (
              <EmptyState
                icon={FileText}
                title="No documents uploaded yet"
                description="Upload a PDF, DOCX, or TXT contract to start indexing and analysis."
                action={
                  <Link to="/upload">
                    <Button variant="primary" size="sm" icon={UploadCloud}>
                      Upload First Contract
                    </Button>
                  </Link>
                }
              />
            ) : (
              <ul className="divide-y divide-slate-100">
                {stats.documents.slice(0, 5).map((doc) => (
                  <li key={doc.document_id} className="flex items-center justify-between gap-3 py-3.5 first:pt-0 last:pb-0">
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2.5">
                        <FileTypeBadge fileType={doc.file_type} />
                        <Link
                          to={`/documents/${doc.document_id}`}
                          className="truncate text-[15.5px] font-semibold text-[#1f1f1f] hover:text-[#0b57d0]"
                        >
                          {doc.filename}
                        </Link>
                      </div>
                      <p className="mt-1 text-[13.5px] text-[#5f6368]">
                        {doc.total_chunks} chunks •{' '}
                        {doc.has_reliable_pagination ? `${doc.total_pages} pages` : 'Paragraph-indexed'}
                      </p>
                    </div>
                    <div className="flex shrink-0 items-center gap-2">
                      <Link
                        to={`/analysis/risks?doc=${doc.document_id}`}
                        className="rounded-full border border-[#dde3ea] px-3.5 py-1.5 text-[13.5px] font-medium text-[#444746] hover:bg-[#f0f4f9]"
                      >
                        Risks
                      </Link>
                      <Link
                        to={`/chat?doc=${doc.document_id}`}
                        className="rounded-full bg-[#e8f0fe] px-3.5 py-1.5 text-[13.5px] font-semibold text-[#0b57d0] hover:bg-[#d3e3fd]"
                      >
                        Chat
                      </Link>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>

        {/* Recent Processing Jobs */}
        <Card>
          <CardHeader
            title="Processing Jobs"
            subtitle="Document ingestion and vector indexing pipeline runs"
            action={
              <Link to="/jobs" className="text-[14px] font-semibold text-[#0b57d0] hover:underline">
                All Jobs
              </Link>
            }
          />
          <CardContent>
            {loading ? (
              <p className="py-6 text-center text-[15px] text-slate-500">Loading jobs…</p>
            ) : stats.jobs.length === 0 ? (
              <EmptyState
                icon={Activity}
                title="No processing jobs yet"
                description="Pipeline stage and indexing metrics appear automatically on upload."
              />
            ) : (
              <ul className="divide-y divide-slate-100">
                {stats.jobs.slice(0, 5).map((job) => (
                  <li key={job.job_id} className="flex min-w-0 items-center justify-between gap-3 py-3.5 first:pt-0 last:pb-0">
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-[15.5px] font-medium text-slate-900">{job.filename}</p>
                      <p className="mt-0.5 text-[13.5px] text-slate-500">
                        Stage: <span className="capitalize">{job.stage}</span> ({job.progress_percent}%)
                      </p>
                    </div>
                    <StatusBadge status={job.status} />
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>

        {/* Recent Conversations */}
        <Card>
          <CardHeader
            title="Recent Conversations"
            subtitle="Resume citation-backed contract Q&A threads"
            action={
              <Link to="/chat" className="text-[14px] font-semibold text-[#0b57d0] hover:underline">
                Open Chat
              </Link>
            }
          />
          <CardContent>
            {loading ? (
              <p className="py-6 text-center text-[15px] text-slate-500">Loading conversations…</p>
            ) : stats.conversations.length === 0 ? (
              <EmptyState
                icon={MessageSquareText}
                title="No conversations started"
                description="Ask questions across one or more uploaded agreements to create a thread."
                action={
                  <Link to="/chat">
                    <Button variant="secondary" size="sm" icon={MessageSquareText}>
                      Start Chat
                    </Button>
                  </Link>
                }
              />
            ) : (
              <ul className="divide-y divide-slate-100">
                {stats.conversations.slice(0, 5).map((conv) => (
                  <li key={conv.conversation_id} className="flex min-w-0 items-center justify-between gap-3 py-3.5 first:pt-0 last:pb-0">
                    <div className="min-w-0 flex-1">
                      <Link
                        to="/chat"
                        className="block truncate text-[15.5px] font-medium text-[#1f1f1f] hover:text-[#0b57d0]"
                      >
                        {conv.title}
                      </Link>
                      <p className="mt-0.5 text-[13.5px] text-slate-500">
                        {conv.message_count} messages • Updated{' '}
                        {new Date(conv.updated_at).toLocaleDateString()}
                      </p>
                    </div>
                    <Badge tone="sky">{conv.document_ids?.length || 'All'} docs</Badge>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>

        {/* Recent Comparisons & Reports */}
        <Card>
          <CardHeader
            title="Recent Comparisons & Reports"
            subtitle="Side-by-side contract diffs and exported PDFs"
            action={
              <div className="flex items-center gap-3 text-[14px] font-semibold">
                <Link to="/comparisons" className="text-[#0b57d0] hover:underline">
                  Comparisons
                </Link>
                <Link to="/reports" className="text-[#0b57d0] hover:underline">
                  Reports
                </Link>
              </div>
            }
          />
          <CardContent className="space-y-4">
            {loading ? (
              <p className="py-6 text-center text-[15px] text-slate-500">Loading activity…</p>
            ) : stats.comparisons.length === 0 && stats.reports.length === 0 ? (
              <EmptyState
                icon={FileDown}
                title="No comparisons or PDF reports yet"
                description="Compare two contract drafts or export an executive PDF report from any uploaded document."
              />
            ) : (
              <div className="space-y-3">
                {stats.comparisons.slice(0, 3).map((cmp) => (
                  <Link
                    key={cmp.comparison_id}
                    to="/comparisons"
                    className="flex min-w-0 items-center justify-between gap-3 rounded-2xl border border-[#e1e6ef] bg-[#f8fafd] px-4 py-3 transition hover:border-[#c2d4f8] hover:bg-[#e8f0fe]/40"
                  >
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-[14.5px] font-semibold text-slate-900">
                        {cmp.document_a_filename} ↔ {cmp.document_b_filename}
                      </p>
                      <p className="mt-0.5 text-[13px] text-slate-500">
                        +{cmp.added_count} added • -{cmp.removed_count} removed • ~
                        {cmp.modified_count} modified
                      </p>
                    </div>
                    <Badge tone="amber" className="shrink-0">Comparison</Badge>
                  </Link>
                ))}
                {stats.reports.slice(0, 3).map((rep) => (
                  <Link
                    key={rep.report_id}
                    to="/reports"
                    className="flex min-w-0 items-center justify-between gap-3 rounded-2xl border border-[#e1e6ef] bg-[#f8fafd] px-4 py-3 transition hover:border-emerald-200 hover:bg-emerald-50/40"
                  >
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-[14.5px] font-semibold text-slate-900">
                        {rep.report_filename}
                      </p>
                      <p className="mt-0.5 truncate text-[13px] text-slate-500">
                        Source: {rep.filename} • {(rep.file_size_bytes / 1024).toFixed(1)} KB
                      </p>
                    </div>
                    <Badge tone="emerald" className="shrink-0">PDF Report</Badge>
                  </Link>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      <LegalDisclaimer />
    </div>
  )
}
