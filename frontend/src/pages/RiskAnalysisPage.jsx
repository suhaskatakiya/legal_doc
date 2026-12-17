import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { AlertTriangle, HelpCircle, Play, RefreshCw, ShieldAlert } from 'lucide-react'
import { LegalDisclaimer, StatusBanner } from '../components/StatusBanner'
import { analysisApi, documentsApi, extractErrorMessage } from '../services/api'

const SEVERITY_BADGE = {
  High: 'bg-rose-100 text-rose-800 border-rose-200',
  Medium: 'bg-amber-100 text-amber-800 border-amber-200',
  Low: 'bg-sky-100 text-sky-800 border-sky-200',
}

export function RiskAnalysisPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const [documents, setDocuments] = useState([])
  const [selectedDocId, setSelectedDocId] = useState(searchParams.get('doc') || '')
  const [riskResult, setRiskResult] = useState(null)
  const [severityFilter, setSeverityFilter] = useState('all')
  const [loading, setLoading] = useState(true)
  const [running, setRunning] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  const loadForDoc = async (docId) => {
    if (!docId) {
      setRiskResult(null)
      return
    }
    setError('')
    try {
      const anl = await analysisApi.getAnalysis(docId)
      setRiskResult(anl.risk_analysis || null)
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to fetch stored risk screening.'))
    }
  }

  useEffect(() => {
    let active = true
    documentsApi
      .list()
      .then((res) => {
        if (!active) return
        const docs = res.documents || []
        setDocuments(docs)
        const target = searchParams.get('doc') || (docs[0]?.document_id ?? '')
        setSelectedDocId(target)
        if (target) loadForDoc(target)
      })
      .catch((err) => {
        if (active) setError(extractErrorMessage(err, 'Failed to load documents.'))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const handleSelectDoc = (docId) => {
    setSelectedDocId(docId)
    setSearchParams(docId ? { doc: docId } : {})
    loadForDoc(docId)
  }

  const handleRunRisk = async (forceRefresh = false) => {
    if (!selectedDocId) return
    setRunning(true)
    setError('')
    setSuccess('')
    try {
      const res = await analysisApi.analyzeRisks(selectedDocId, { forceRefresh })
      setRiskResult(res)
      setSuccess('Preliminary legal risk screening completed.')
    } catch (err) {
      setError(extractErrorMessage(err, 'Risk analysis failed.'))
    } finally {
      setRunning(false)
    }
  }

  const findings = riskResult?.findings || []
  const filtered =
    severityFilter === 'all' ? findings : findings.filter((f) => f.severity === severityFilter)

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Legal Risk Screening
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Preliminary Low/Medium/High screening indicators and lawyer review questions.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <select
            value={selectedDocId}
            onChange={(e) => handleSelectDoc(e.target.value)}
            disabled={loading || documents.length === 0}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800 focus:border-indigo-500 focus:outline-none"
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

          <button
            type="button"
            disabled={!selectedDocId || running}
            onClick={() => handleRunRisk(false)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
          >
            <Play className="h-3.5 w-3.5" />
            <span>{running ? 'Screening…' : 'Run Risk Screening'}</span>
          </button>

          <button
            type="button"
            disabled={!selectedDocId || running}
            onClick={() => handleRunRisk(true)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-60"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${running ? 'animate-spin' : ''}`} />
            <span>Re-screen</span>
          </button>
        </div>
      </div>

      <StatusBanner type="error" message={error} onDismiss={() => setError('')} />
      <StatusBanner type="success" message={success} onDismiss={() => setSuccess('')} />

      {!riskResult ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-10 text-center">
          <ShieldAlert className="mx-auto h-8 w-8 text-slate-400" />
          <p className="mt-3 text-sm font-medium text-slate-700">
            No risk screening stored yet for this document.
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Click “Run Risk Screening” to detect unfavorable, ambiguous, or missing clauses.
          </p>
        </div>
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-3">
            {[
              { label: 'High Severity Flags', key: 'High', count: riskResult.high_risk_count, cls: 'border-rose-200 bg-rose-50 text-rose-900' },
              { label: 'Medium Severity Flags', key: 'Medium', count: riskResult.medium_risk_count, cls: 'border-amber-200 bg-amber-50 text-amber-900' },
              { label: 'Low Severity Flags', key: 'Low', count: riskResult.low_risk_count, cls: 'border-sky-200 bg-sky-50 text-sky-900' },
            ].map((item) => (
              <button
                key={item.key}
                type="button"
                onClick={() =>
                  setSeverityFilter(severityFilter === item.key ? 'all' : item.key)
                }
                className={`rounded-xl border p-4 text-left transition ${item.cls} ${
                  severityFilter === item.key ? 'ring-2 ring-indigo-500' : ''
                }`}
              >
                <p className="text-2xl font-bold">{item.count}</p>
                <p className="text-xs font-semibold">{item.label}</p>
              </button>
            ))}
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
            <h2 className="text-sm font-semibold text-slate-900">Screening Note</h2>
            <p className="mt-1 text-sm text-slate-700">{riskResult.overall_screening_note}</p>

            {riskResult.potentially_missing_clauses?.length > 0 && (
              <div className="mt-4">
                <p className="text-xs font-semibold text-slate-600 uppercase">
                  Potentially Missing Clauses (Not Observed in Indexed Text)
                </p>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {riskResult.potentially_missing_clauses.map((c) => (
                    <span
                      key={c}
                      className="rounded-full border border-amber-200 bg-amber-50 px-2.5 py-0.5 text-xs font-medium text-amber-800 capitalize"
                    >
                      {c.replace('_', ' ')}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>

          <div className="space-y-4">
            {filtered.map((finding) => (
              <div
                key={finding.finding_id}
                className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span
                      className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold ${
                        SEVERITY_BADGE[finding.severity] || 'bg-slate-100 text-slate-700'
                      }`}
                    >
                      {finding.severity}
                    </span>
                    <span className="text-xs font-medium text-slate-500 capitalize">
                      {finding.category.replace(/_/g, ' ')}
                    </span>
                  </div>
                  {finding.page_locator && (
                    <span className="text-xs text-slate-500">
                      {finding.page_locator}
                      {finding.section_heading ? ` • ${finding.section_heading}` : ''}
                    </span>
                  )}
                </div>

                <h3 className="mt-2 text-base font-semibold text-slate-900">{finding.title}</h3>
                <p className="mt-1.5 text-sm text-slate-700">{finding.explanation}</p>

                <div className="mt-3 rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700">
                  <p className="mb-1 font-semibold text-slate-600 uppercase">
                    Supporting Evidence {finding.source_id ? `[${finding.source_id}]` : ''}
                  </p>
                  <p className="italic">“{finding.supporting_text}”</p>
                </div>

                <div className="mt-3 grid gap-3 sm:grid-cols-2">
                  <div className="rounded-lg border border-amber-100 bg-amber-50/50 p-3 text-xs">
                    <p className="mb-1 flex items-center gap-1 font-semibold text-amber-900">
                      <AlertTriangle className="h-3.5 w-3.5" />
                      <span>Reason for Human Review</span>
                    </p>
                    <p className="text-amber-950">{finding.reason_for_human_review}</p>
                  </div>
                  <div className="rounded-lg border border-indigo-100 bg-indigo-50/50 p-3 text-xs">
                    <p className="mb-1 flex items-center gap-1 font-semibold text-indigo-900">
                      <HelpCircle className="h-3.5 w-3.5" />
                      <span>Questions to Discuss with a Lawyer</span>
                    </p>
                    <ul className="list-disc space-y-1 pl-4 text-indigo-950">
                      {finding.questions_for_lawyer.map((q, idx) => (
                        <li key={idx}>{q}</li>
                      ))}
                    </ul>
                  </div>
                </div>
              </div>
            ))}
          </div>

          <LegalDisclaimer text={riskResult.legal_disclaimer} />
        </>
      )}
    </div>
  )
}
