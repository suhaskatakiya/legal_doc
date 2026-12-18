import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Activity, AlertTriangle, CheckCircle2, Clock, RefreshCw, UploadCloud } from 'lucide-react'
import { StatusBanner } from '../components/StatusBanner'
import {
  Button,
  Card,
  EmptyState,
  PageHeader,
  StatCard,
  StatusBadge,
  TableSkeleton,
  Tabs,
} from '../components/ui'
import { documentsApi, extractErrorMessage } from '../services/api'

export function ProcessingJobsPage() {
  const [jobs, setJobs] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [statusFilter, setStatusFilter] = useState('all')

  const loadJobs = async () => {
    setLoading(true)
    setError('')
    try {
      const res = await documentsApi.listJobs()
      setJobs(res.jobs || [])
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load processing jobs.'))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    let active = true
    documentsApi
      .listJobs()
      .then((res) => {
        if (active) setJobs(res.jobs || [])
      })
      .catch((err) => {
        if (active) setError(extractErrorMessage(err, 'Failed to load processing jobs.'))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [])

  const completed = jobs.filter((j) => j.status === 'completed').length
  const failed = jobs.filter((j) => j.status === 'failed').length
  const activeCount = jobs.length - completed - failed

  const filtered =
    statusFilter === 'all' ? jobs : jobs.filter((j) => j.status === statusFilter)

  return (
    <div className="space-y-6">
      <PageHeader
        title="Processing Jobs"
        description="Track extraction, chunking, embedding, and Qdrant/BM25 indexing status per upload."
        actions={
          <Button
            variant="secondary"
            size="sm"
            icon={RefreshCw}
            loading={loading}
            onClick={loadJobs}
          >
            Refresh Status
          </Button>
        }
      />

      <StatusBanner type="error" message={error} onDismiss={() => setError('')} />

      {!loading && jobs.length > 0 && (
        <div className="grid gap-4 sm:grid-cols-3">
          <StatCard label="Completed Runs" value={completed} icon={CheckCircle2} tone="emerald" />
          <StatCard label="In Progress" value={activeCount} icon={Clock} tone="amber" />
          <StatCard label="Failed Runs" value={failed} icon={AlertTriangle} tone="rose" />
        </div>
      )}

      {!loading && jobs.length > 0 && (
        <Tabs
          activeTab={statusFilter}
          onChange={setStatusFilter}
          tabs={[
            { id: 'all', label: 'All Jobs', count: jobs.length },
            { id: 'completed', label: 'Completed', count: completed },
            { id: 'failed', label: 'Failed', count: failed },
          ]}
        />
      )}

      {loading ? (
        <TableSkeleton rows={5} columns={5} />
      ) : filtered.length === 0 ? (
        <EmptyState
          icon={Activity}
          title={
            jobs.length === 0
              ? 'No processing jobs recorded yet.'
              : 'No jobs match this status filter.'
          }
          description="Upload a contract to inspect real-time ingestion stages and vector indexing history."
          action={
            jobs.length === 0 && (
              <Link to="/upload">
                <Button variant="primary" size="sm" icon={UploadCloud}>
                  Upload a Document
                </Button>
              </Link>
            )
          }
        />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-[15px]">
              <thead className="bg-slate-50/80 text-[13px] font-semibold tracking-wider text-slate-500 uppercase">
                <tr>
                  <th className="px-5 py-3.5">File / Job ID</th>
                  <th className="px-4 py-3.5">Status</th>
                  <th className="px-4 py-3.5">Stage &amp; Progress</th>
                  <th className="px-4 py-3.5">Details</th>
                  <th className="px-5 py-3.5">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filtered.map((job) => (
                  <tr key={job.job_id} className="transition-colors hover:bg-slate-50/70">
                    <td className="px-5 py-4">
                      <p className="text-[15.5px] font-semibold text-slate-900">{job.filename}</p>
                      <p className="mt-1 font-mono text-[13px] text-slate-500">{job.job_id}</p>
                    </td>
                    <td className="px-4 py-4">
                      <StatusBadge status={job.status} />
                    </td>
                    <td className="px-4 py-4">
                      <div className="flex items-center justify-between gap-2 text-[14px]">
                        <span className="font-medium text-slate-700 capitalize">{job.stage}</span>
                        <span className="text-slate-500 tabular-nums">{job.progress_percent}%</span>
                      </div>
                      <div className="mt-2 h-2 w-40 overflow-hidden rounded-full bg-slate-200">
                        <div
                          className={`h-full rounded-full ${
                            job.status === 'failed'
                              ? 'bg-rose-500'
                              : job.status === 'completed'
                                ? 'bg-emerald-500'
                                : 'bg-[#0b57d0]'
                          }`}
                          style={{ width: `${job.progress_percent}%` }}
                        />
                      </div>
                    </td>
                    <td className="px-4 py-4 text-[14px]">
                      {job.error_message ? (
                        <span className="font-medium text-rose-700">{job.error_message}</span>
                      ) : job.document_id ? (
                        <Link
                          to={`/documents/${job.document_id}`}
                          className="font-semibold text-[#0b57d0] hover:underline"
                        >
                          Open Document ({job.document_id})
                        </Link>
                      ) : (
                        <span className="text-slate-400">—</span>
                      )}
                    </td>
                    <td className="px-5 py-4 text-[14px] text-slate-500">
                      {new Date(job.created_at).toLocaleString()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  )
}
