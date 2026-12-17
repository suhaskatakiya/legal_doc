import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Activity, RefreshCw } from 'lucide-react'
import { StatusBanner } from '../components/StatusBanner'
import { documentsApi, extractErrorMessage } from '../services/api'

export function ProcessingJobsPage() {
  const [jobs, setJobs] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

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

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Processing Jobs</h1>
          <p className="mt-1 text-sm text-slate-600">
            Track extraction, chunking, embedding, and Qdrant/BM25 indexing status per upload.
          </p>
        </div>
        <button
          type="button"
          onClick={loadJobs}
          disabled={loading}
          className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
          <span>Refresh Status</span>
        </button>
      </div>

      <StatusBanner type="error" message={error} onDismiss={() => setError('')} />

      {loading ? (
        <div className="rounded-xl border border-slate-200 bg-white p-10 text-center text-sm text-slate-500">
          Loading processing jobs…
        </div>
      ) : jobs.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-10 text-center">
          <Activity className="mx-auto h-8 w-8 text-slate-400" />
          <p className="mt-3 text-sm font-medium text-slate-700">No processing jobs recorded yet.</p>
          <Link
            to="/upload"
            className="mt-3 inline-block rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
          >
            Upload a Document
          </Link>
        </div>
      ) : (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xs">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
              <thead className="bg-slate-50 text-xs font-semibold text-slate-600 uppercase">
                <tr>
                  <th className="px-4 py-3">File / Job ID</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Stage & Progress</th>
                  <th className="px-4 py-3">Details</th>
                  <th className="px-4 py-3">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {jobs.map((job) => (
                  <tr key={job.job_id} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3.5">
                      <p className="font-semibold text-slate-900">{job.filename}</p>
                      <p className="text-xs text-slate-500">
                        <code>{job.job_id}</code>
                      </p>
                    </td>
                    <td className="px-4 py-3.5">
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
                    </td>
                    <td className="px-4 py-3.5">
                      <p className="text-xs font-medium text-slate-700 capitalize">{job.stage}</p>
                      <div className="mt-1 h-1.5 w-32 overflow-hidden rounded-full bg-slate-200">
                        <div
                          className={`h-full ${
                            job.status === 'failed' ? 'bg-rose-500' : 'bg-indigo-600'
                          }`}
                          style={{ width: `${job.progress_percent}%` }}
                        />
                      </div>
                    </td>
                    <td className="px-4 py-3.5 text-xs">
                      {job.error_message ? (
                        <span className="text-rose-700">{job.error_message}</span>
                      ) : job.document_id ? (
                        <Link
                          to={`/documents/${job.document_id}`}
                          className="font-semibold text-indigo-600 hover:underline"
                        >
                          Open Document ({job.document_id})
                        </Link>
                      ) : (
                        <span className="text-slate-500">—</span>
                      )}
                    </td>
                    <td className="px-4 py-3.5 text-xs text-slate-500">
                      {new Date(job.created_at).toLocaleString()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}
