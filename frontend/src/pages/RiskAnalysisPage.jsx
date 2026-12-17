import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import {
  AlertTriangle,
  ExternalLink,
  HelpCircle,
  Play,
  RefreshCw,
  ShieldAlert,
} from 'lucide-react'
import { LegalDisclaimer, StatusBanner } from '../components/StatusBanner'
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  EmptyState,
  PageHeader,
  RiskBadge,
  Select,
  Skeleton,
} from '../components/ui'
import { useToast } from '../hooks/useToast'
import { analysisApi, documentsApi, extractErrorMessage } from '../services/api'

const SEVERITY_ACCENT = {
  High: 'border-l-rose-500',
  Medium: 'border-l-amber-500',
  Low: 'border-l-sky-500',
}

export function RiskAnalysisPage() {
  const toast = useToast()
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
    setSeverityFilter('all')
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
      const msg = extractErrorMessage(err, 'Risk analysis failed.')
      setError(msg)
      toast.error(msg)
    } finally {
      setRunning(false)
    }
  }

  const findings = riskResult?.findings || []
  const filtered =
    severityFilter === 'all' ? findings : findings.filter((f) => f.severity === severityFilter)

  return (
    <div className="space-y-6">
      <PageHeader
        title="Legal Risk Screening"
        description="Preliminary Low/Medium/High screening indicators paired with supporting excerpts and lawyer questions."
        actions={
          <div className="flex flex-wrap items-center gap-2.5">
            <Select
              aria-label="Select contract document"
              value={selectedDocId}
              onChange={(e) => handleSelectDoc(e.target.value)}
              disabled={loading || documents.length === 0}
              className="min-w-[210px]"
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

            <Button
              variant="primary"
              size="sm"
              icon={Play}
              loading={running}
              disabled={!selectedDocId || running}
              onClick={() => handleRunRisk(false)}
            >
              {running ? 'Screening…' : 'Run Risk Screening'}
            </Button>

            <Button
              variant="secondary"
              size="sm"
              icon={RefreshCw}
              disabled={!selectedDocId || running}
              onClick={() => handleRunRisk(true)}
            >
              Re-screen
            </Button>
          </div>
        }
      />

      <StatusBanner type="error" message={error} onDismiss={() => setError('')} />
      <StatusBanner type="success" message={success} onDismiss={() => setSuccess('')} />

      {loading ? (
        <div className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-3">
            <Skeleton className="h-24" />
            <Skeleton className="h-24" />
            <Skeleton className="h-24" />
          </div>
          <Skeleton className="h-44" />
        </div>
      ) : !riskResult ? (
        <EmptyState
          icon={ShieldAlert}
          title="No risk screening stored yet for this document."
          description="Run preliminary screening to surface potentially unfavorable, ambiguous, or missing clauses alongside questions for counsel."
          action={
            selectedDocId && (
              <Button
                variant="primary"
                size="sm"
                icon={Play}
                loading={running}
                onClick={() => handleRunRisk(false)}
              >
                Run Risk Screening
              </Button>
            )
          }
        />
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-3">
            {[
              {
                label: 'High Severity Flags',
                key: 'High',
                count: riskResult.high_risk_count,
                cls: 'border-rose-200 bg-rose-50/70 text-rose-950 hover:border-rose-300',
              },
              {
                label: 'Medium Severity Flags',
                key: 'Medium',
                count: riskResult.medium_risk_count,
                cls: 'border-amber-200 bg-amber-50/70 text-amber-950 hover:border-amber-300',
              },
              {
                label: 'Low Severity Flags',
                key: 'Low',
                count: riskResult.low_risk_count,
                cls: 'border-sky-200 bg-sky-50/70 text-sky-950 hover:border-sky-300',
              },
            ].map((item) => (
              <button
                key={item.key}
                type="button"
                onClick={() =>
                  setSeverityFilter(severityFilter === item.key ? 'all' : item.key)
                }
                className={`rounded-xl border p-5 text-left transition ${item.cls} ${
                  severityFilter === item.key ? 'ring-2 ring-indigo-500 ring-offset-1' : ''
                }`}
              >
                <div className="flex items-center justify-between">
                  <p className="text-3xl font-bold tabular-nums">{item.count}</p>
                  <RiskBadge severity={item.key} />
                </div>
                <p className="mt-2 text-xs font-semibold">{item.label}</p>
              </button>
            ))}
          </div>

          <Card>
            <CardHeader
              title="Preliminary Screening Summary"
              subtitle="Non-definitive triage indicators requiring qualified attorney review"
              action={
                <div className="flex items-center gap-3">
                  {severityFilter !== 'all' && (
                    <button
                      type="button"
                      onClick={() => setSeverityFilter('all')}
                      className="text-xs font-semibold text-indigo-600 hover:underline"
                    >
                      Show all ({findings.length})
                    </button>
                  )}
                  {selectedDocId && (
                    <Link
                      to={`/documents/${selectedDocId}`}
                      className="inline-flex items-center gap-1 text-xs font-semibold text-indigo-600 hover:underline"
                    >
                      <span>View Source Document</span>
                      <ExternalLink className="h-3 w-3" />
                    </Link>
                  )}
                </div>
              }
            />
            <CardContent className="space-y-4">
              <p className="text-sm leading-relaxed text-slate-700">
                {riskResult.overall_screening_note}
              </p>

              {riskResult.potentially_missing_clauses?.length > 0 && (
                <div className="border-t border-slate-100 pt-3.5">
                  <p className="text-[11px] font-semibold tracking-wider text-slate-500 uppercase">
                    Potentially Missing Clauses (Not Observed in Indexed Text)
                  </p>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {riskResult.potentially_missing_clauses.map((c) => (
                      <Badge key={c} tone="amber" className="capitalize">
                        {c.replace(/_/g, ' ')}
                      </Badge>
                    ))}
                  </div>
                </div>
              )}
            </CardContent>
          </Card>

          <div className="space-y-4">
            {filtered.map((finding) => (
              <Card
                key={finding.finding_id}
                className={`border-l-4 ${SEVERITY_ACCENT[finding.severity] || 'border-l-slate-300'}`}
              >
                <CardContent className="space-y-3.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <RiskBadge severity={finding.severity} />
                      <Badge tone="neutral" className="capitalize">
                        {finding.category.replace(/_/g, ' ')}
                      </Badge>
                    </div>
                    {finding.page_locator && (
                      <span className="text-xs font-medium text-slate-500">
                        {finding.page_locator}
                        {finding.section_heading ? ` • ${finding.section_heading}` : ''}
                      </span>
                    )}
                  </div>

                  <div>
                    <h3 className="text-base font-semibold text-slate-900">{finding.title}</h3>
                    <p className="mt-1.5 text-sm leading-relaxed text-slate-700">
                      {finding.explanation}
                    </p>
                  </div>

                  <div className="rounded-xl border border-slate-200 bg-slate-50/80 p-3.5 text-xs text-slate-700">
                    <p className="mb-1 text-[11px] font-semibold tracking-wider text-slate-500 uppercase">
                      Supporting Evidence {finding.source_id ? `[${finding.source_id}]` : ''}
                    </p>
                    <p className="leading-relaxed italic">“{finding.supporting_text}”</p>
                  </div>

                  <div className="grid gap-3 sm:grid-cols-2">
                    <div className="rounded-xl border border-amber-200/80 bg-amber-50/50 p-3.5 text-xs">
                      <p className="mb-1.5 flex items-center gap-1.5 font-semibold text-amber-900">
                        <AlertTriangle className="h-3.5 w-3.5 text-amber-600" />
                        <span>Reason for Human Review</span>
                      </p>
                      <p className="leading-relaxed text-amber-950">
                        {finding.reason_for_human_review}
                      </p>
                    </div>
                    <div className="rounded-xl border border-indigo-200/80 bg-indigo-50/50 p-3.5 text-xs">
                      <p className="mb-1.5 flex items-center gap-1.5 font-semibold text-indigo-900">
                        <HelpCircle className="h-3.5 w-3.5 text-indigo-600" />
                        <span>Questions to Discuss with a Lawyer</span>
                      </p>
                      <ul className="list-disc space-y-1 pl-4 leading-relaxed text-indigo-950">
                        {finding.questions_for_lawyer.map((q, idx) => (
                          <li key={idx}>{q}</li>
                        ))}
                      </ul>
                    </div>
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>

          <LegalDisclaimer text={riskResult.legal_disclaimer} />
        </>
      )}
    </div>
  )
}
