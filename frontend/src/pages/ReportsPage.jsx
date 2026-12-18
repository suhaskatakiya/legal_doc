import { useEffect, useState } from 'react'
import { Download, FileDown, FilePlus2, RefreshCw, Trash2 } from 'lucide-react'
import { LegalDisclaimer, StatusBanner } from '../components/StatusBanner'
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  ConfirmDialog,
  EmptyState,
  PageHeader,
  Select,
  TableSkeleton,
} from '../components/ui'
import { useToast } from '../hooks/useToast'
import {
  comparisonsApi,
  documentsApi,
  extractErrorMessage,
  reportsApi,
  triggerBlobDownload,
} from '../services/api'

export function ReportsPage() {
  const toast = useToast()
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
  const [confirmReport, setConfirmReport] = useState(null)
  const [deleting, setDeleting] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  const refreshReports = async () => {
    setLoading(true)
    setError('')
    try {
      const [docsRes, cmpRes, repRes] = await Promise.all([
        documentsApi.list(),
        comparisonsApi.list(),
        reportsApi.list(),
      ])
      const docs = docsRes.documents || []
      setDocuments(docs)
      setComparisons(cmpRes.comparisons || [])
      setReports(repRes.reports || [])
      if (!docId && docs.length > 0) setDocId(docs[0].document_id)
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load PDF reports.'))
    } finally {
      setLoading(false)
    }
  }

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
      const msg = extractErrorMessage(err, 'Failed to generate PDF report.')
      setError(msg)
      toast.error(msg)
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
      toast.success(`Downloaded "${report.report_filename}".`)
    } catch (err) {
      const msg = extractErrorMessage(err, 'Failed to download PDF report.')
      setError(msg)
      toast.error(msg)
    } finally {
      setDownloadingId(null)
    }
  }

  const handleConfirmDelete = async () => {
    if (!confirmReport) return
    setDeleting(true)
    setError('')
    try {
      await reportsApi.delete(confirmReport.report_id)
      setReports((prev) => prev.filter((r) => r.report_id !== confirmReport.report_id))
      setConfirmReport(null)
      setSuccess('PDF report deleted.')
      toast.success('PDF report deleted.')
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to delete PDF report.'))
    } finally {
      setDeleting(false)
    }
  }

  const eligibleComparisons = comparisons.filter(
    (c) => !docId || c.document_a_id === docId || c.document_b_id === docId,
  )

  return (
    <div className="space-y-6">
      <PageHeader
        title="PDF Analysis Reports"
        description="Generate and download structured PDF dossiers containing clauses, risks, comparisons, and legal disclaimers."
        badge={<Badge tone="emerald">{reports.length} reports</Badge>}
        actions={
          <Button
            variant="secondary"
            size="sm"
            icon={RefreshCw}
            loading={loading}
            onClick={refreshReports}
          >
            Refresh
          </Button>
        }
      />

      <StatusBanner type="error" message={error} onDismiss={() => setError('')} />
      <StatusBanner type="success" message={success} onDismiss={() => setSuccess('')} />

      <Card>
        <CardHeader
          title="Generate New PDF Report"
          subtitle="Combine document analysis, extracted evidence, and optional comparisons"
        />
        <CardContent>
          <form onSubmit={handleGenerate} className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <Select
                id="rep-doc-select"
                label="Target Document"
                value={docId}
                onChange={(e) => {
                  setDocId(e.target.value)
                  setComparisonId('')
                }}
                disabled={loading || documents.length === 0}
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
              </Select>

              <Select
                id="rep-cmp-select"
                label="Include Comparison (Optional)"
                value={comparisonId}
                onChange={(e) => setComparisonId(e.target.value)}
              >
                <option value="">None (Document analysis only)</option>
                {eligibleComparisons.map((c) => (
                  <option key={c.comparison_id} value={c.comparison_id}>
                    {c.document_a_filename} ↔ {c.document_b_filename}
                  </option>
                ))}
              </Select>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-4 border-t border-slate-100 pt-4">
              <div className="flex flex-wrap gap-5 text-[14.5px] font-medium text-slate-700">
                <label className="flex cursor-pointer items-center gap-2.5">
                  <input
                    type="checkbox"
                    checked={includeClauses}
                    onChange={(e) => setIncludeClauses(e.target.checked)}
                    className="h-4 w-4 rounded border-slate-300 text-indigo-600"
                  />
                  <span>Include Extracted Clauses</span>
                </label>
                <label className="flex cursor-pointer items-center gap-2.5">
                  <input
                    type="checkbox"
                    checked={includeRisks}
                    onChange={(e) => setIncludeRisks(e.target.checked)}
                    className="h-4 w-4 rounded border-slate-300 text-indigo-600"
                  />
                  <span>Include Risk Findings</span>
                </label>
                <label className="flex cursor-pointer items-center gap-2.5">
                  <input
                    type="checkbox"
                    checked={forceRefresh}
                    onChange={(e) => setForceRefresh(e.target.checked)}
                    className="h-4 w-4 rounded border-slate-300 text-indigo-600"
                  />
                  <span>Re-run AI analysis fresh</span>
                </label>
              </div>

              <Button
                type="submit"
                variant="primary"
                size="sm"
                loading={generating}
                disabled={generating || !docId}
                icon={FilePlus2}
              >
                {generating ? 'Generating PDF…' : 'Generate PDF Report'}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {loading ? (
        <TableSkeleton rows={4} columns={5} />
      ) : reports.length === 0 ? (
        <EmptyState
          icon={FileDown}
          title="No PDF reports generated yet."
          description="Select a document above and click “Generate PDF Report” to export an evidence-cited PDF summary."
        />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-[15px]">
              <thead className="bg-slate-50/80 text-[13px] font-semibold tracking-wider text-slate-500 uppercase">
                <tr>
                  <th className="px-5 py-3.5">Report File</th>
                  <th className="px-4 py-3.5">Source Document</th>
                  <th className="px-4 py-3.5">Type</th>
                  <th className="px-4 py-3.5">Size &amp; Status</th>
                  <th className="px-5 py-3.5 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {reports.map((rep) => (
                  <tr key={rep.report_id} className="transition-colors hover:bg-slate-50/70">
                    <td className="px-5 py-4">
                      <p className="text-[15.5px] font-semibold text-slate-900">{rep.report_filename}</p>
                      <p className="mt-1 font-mono text-[13px] text-slate-500">
                        {rep.report_id}
                      </p>
                    </td>
                    <td className="px-4 py-4 text-[14.5px] font-medium text-slate-700">
                      {rep.filename}
                    </td>
                    <td className="px-4 py-4">
                      <Badge tone="indigo" className="capitalize">
                        {rep.report_type.replace(/_/g, ' ')}
                      </Badge>
                    </td>
                    <td className="px-4 py-4 text-[14.5px] text-slate-600">
                      <div className="flex items-center gap-2">
                        <span className="tabular-nums">
                          {(rep.file_size_bytes / 1024).toFixed(1)} KB
                        </span>
                        <Badge tone="emerald" dot>
                          Ready
                        </Badge>
                      </div>
                    </td>
                    <td className="px-5 py-4">
                      <div className="flex justify-end gap-2">
                        <Button
                          variant="primary"
                          size="sm"
                          icon={Download}
                          loading={downloadingId === rep.report_id}
                          onClick={() => handleDownload(rep)}
                        >
                          {downloadingId === rep.report_id ? 'Downloading…' : 'Download'}
                        </Button>
                        <Button
                          variant="dangerSubtle"
                          size="sm"
                          icon={Trash2}
                          onClick={() => setConfirmReport(rep)}
                        >
                          Delete
                        </Button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      <LegalDisclaimer />

      <ConfirmDialog
        open={Boolean(confirmReport)}
        onClose={() => setConfirmReport(null)}
        onConfirm={handleConfirmDelete}
        loading={deleting}
        title="Delete PDF report?"
        confirmLabel="Delete Report"
        message={
          confirmReport
            ? `Delete generated PDF report "${confirmReport.report_filename}" permanently?`
            : ''
        }
      />
    </div>
  )
}
