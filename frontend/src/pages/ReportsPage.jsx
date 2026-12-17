import { useEffect, useState } from 'react'
import { Download, FileDown, FilePlus2, Trash2 } from 'lucide-react'
import { LegalDisclaimer, StatusBanner } from '../components/StatusBanner'
import {
  comparisonsApi,
  documentsApi,
  extractErrorMessage,
  reportsApi,
  triggerBlobDownload,
} from '../services/api'

export function ReportsPage() {
  const [documents, setDocuments] = useState([])
  const [comparisons, setComparisons] = useState([])
  const [reports, setReports] = useState([])
  const [docId, setDocId] = useState('')
  const [comparisonId, setComparisonId] = useState('')
  const [includeClauses, setIncludeClauses] = useState(true)
  const [includeRisks, setIncludeRisks] = useState(true)
  const [forceRefresh, setForceRefresh] = useState(false)
  const [loading, setLoading] = useState(true)
  const [generating, setGenerating] = useState(false)
  const [downloadingId, setDownloadingId] = useState(null)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  useEffect(() => {
    let active = true
    Promise.all([documentsApi.list(), comparisonsApi.list(), reportsApi.list()])
      .then(([docsRes, cmpRes, repRes]) => {
        if (!active) return
        const docs = docsRes.documents || []
        setDocuments(docs)
        setComparisons(cmpRes.comparisons || [])
        setReports(repRes.reports || [])
        if (docs.length > 0) setDocId(docs[0].document_id)
      })
      .catch((err) => {
        if (active) setError(extractErrorMessage(err, 'Failed to load PDF reports.'))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [])

  const handleGenerate = async (e) => {
    e.preventDefault()
    if (!docId) {
      setError('Select a document to generate a report.')
      return
    }
    setGenerating(true)
    setError('')
    setSuccess('')
    try {
      const created = await reportsApi.generate(docId, {
        includeClauses,
        includeRisks,
        comparisonId: comparisonId || null,
        forceRefreshAnalysis: forceRefresh,
      })
      setReports((prev) => [created, ...prev])
      setSuccess(`Generated PDF report "${created.report_filename}".`)
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to generate PDF report.'))
    } finally {
      setGenerating(false)
    }
  }

  const handleDownload = async (report) => {
    setDownloadingId(report.report_id)
    setError('')
    try {
      const blob = await reportsApi.downloadBlob(report.report_id)
      triggerBlobDownload(blob, report.report_filename)
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to download PDF report.'))
    } finally {
      setDownloadingId(null)
    }
  }

  const handleDelete = async (report) => {
    if (!window.confirm(`Delete report "${report.report_filename}"?`)) return
    setError('')
    try {
      await reportsApi.delete(report.report_id)
      setReports((prev) => prev.filter((r) => r.report_id !== report.report_id))
      setSuccess('PDF report deleted.')
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to delete PDF report.'))
    }
  }

  const eligibleComparisons = comparisons.filter(
    (c) => !docId || c.document_a_id === docId || c.document_b_id === docId,
  )

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">PDF Analysis Reports</h1>
        <p className="mt-1 text-sm text-slate-600">
          Generate and download structured PDF reports containing clauses, risks, comparisons, and
          legal disclaimers.
        </p>
      </div>

      <StatusBanner type="error" message={error} onDismiss={() => setError('')} />
      <StatusBanner type="success" message={success} onDismiss={() => setSuccess('')} />

      <form
        onSubmit={handleGenerate}
        className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
      >
        <h2 className="text-sm font-semibold text-slate-900">Generate New PDF Report</h2>
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="block text-xs font-semibold text-slate-700">Target Document</label>
            <select
              value={docId}
              onChange={(e) => {
                setDocId(e.target.value)
                setComparisonId('')
              }}
              disabled={loading || documents.length === 0}
              className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
            >
              {documents.length === 0 ? (
                <option value="">No documents available</option>
              ) : (
                documents.map((d) => (
                  <option key={d.document_id} value={d.document_id}>
                    {d.filename}
                  </option>
                ))
              )}
            </select>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700">
              Include Comparison (Optional)
            </label>
            <select
              value={comparisonId}
              onChange={(e) => setComparisonId(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
            >
              <option value="">None (Document analysis only)</option>
              {eligibleComparisons.map((c) => (
                <option key={c.comparison_id} value={c.comparison_id}>
                  {c.document_a_filename} ↔ {c.document_b_filename}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-4 pt-1">
          <div className="flex flex-wrap gap-4 text-xs font-medium text-slate-700">
            <label className="flex items-center gap-1.5">
              <input
                type="checkbox"
                checked={includeClauses}
                onChange={(e) => setIncludeClauses(e.target.checked)}
                className="rounded border-slate-300 text-indigo-600"
              />
              <span>Include Extracted Clauses</span>
            </label>
            <label className="flex items-center gap-1.5">
              <input
                type="checkbox"
                checked={includeRisks}
                onChange={(e) => setIncludeRisks(e.target.checked)}
                className="rounded border-slate-300 text-indigo-600"
              />
              <span>Include Risk Findings</span>
            </label>
            <label className="flex items-center gap-1.5">
              <input
                type="checkbox"
                checked={forceRefresh}
                onChange={(e) => setForceRefresh(e.target.checked)}
                className="rounded border-slate-300 text-indigo-600"
              />
              <span>Re-run AI analysis fresh</span>
            </label>
          </div>

          <button
            type="submit"
            disabled={generating || !docId}
            className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
          >
            <FilePlus2 className="h-4 w-4" />
            <span>{generating ? 'Generating PDF…' : 'Generate PDF Report'}</span>
          </button>
        </div>
      </form>

      {loading ? (
        <div className="rounded-xl border border-slate-200 bg-white p-10 text-center text-sm text-slate-500">
          Loading saved PDF reports…
        </div>
      ) : reports.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-10 text-center">
          <FileDown className="mx-auto h-8 w-8 text-slate-400" />
          <p className="mt-3 text-sm font-medium text-slate-700">No PDF reports generated yet.</p>
        </div>
      ) : (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xs">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
              <thead className="bg-slate-50 text-xs font-semibold text-slate-600 uppercase">
                <tr>
                  <th className="px-4 py-3">Report File</th>
                  <th className="px-4 py-3">Source Document</th>
                  <th className="px-4 py-3">Type</th>
                  <th className="px-4 py-3">Size</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {reports.map((rep) => (
                  <tr key={rep.report_id} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3.5">
                      <p className="font-semibold text-slate-900">{rep.report_filename}</p>
                      <p className="text-xs text-slate-500">
                        <code>{rep.report_id}</code>
                      </p>
                    </td>
                    <td className="px-4 py-3.5 text-xs text-slate-700">{rep.filename}</td>
                    <td className="px-4 py-3.5">
                      <span className="rounded-full bg-indigo-50 px-2.5 py-0.5 text-xs font-semibold text-indigo-700 capitalize">
                        {rep.report_type.replace('_', ' ')}
                      </span>
                    </td>
                    <td className="px-4 py-3.5 text-xs text-slate-600">
                      {(rep.file_size_bytes / 1024).toFixed(1)} KB
                    </td>
                    <td className="px-4 py-3.5">
                      <div className="flex justify-end gap-2">
                        <button
                          type="button"
                          disabled={downloadingId === rep.report_id}
                          onClick={() => handleDownload(rep)}
                          className="inline-flex items-center gap-1 rounded-md bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
                        >
                          <Download className="h-3.5 w-3.5" />
                          <span>{downloadingId === rep.report_id ? 'Downloading…' : 'Download'}</span>
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDelete(rep)}
                          className="inline-flex items-center gap-1 rounded-md bg-rose-50 px-2.5 py-1.5 text-xs font-semibold text-rose-700 hover:bg-rose-100"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                          <span>Delete</span>
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <LegalDisclaimer />
    </div>
  )
}
