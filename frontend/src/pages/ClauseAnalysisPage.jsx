import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import {
  ChevronDown,
  ChevronUp,
  ExternalLink,
  FileCheck2,
  History,
  Play,
  RefreshCw,
  Trash2,
} from 'lucide-react'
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
  Skeleton,
} from '../components/ui'
import { useToast } from '../hooks/useToast'
import { analysisApi, documentsApi, extractErrorMessage } from '../services/api'

export function ClauseAnalysisPage() {
  const toast = useToast()
  const [searchParams, setSearchParams] = useSearchParams()
  const [documents, setDocuments] = useState([])
  const [selectedDocId, setSelectedDocId] = useState(searchParams.get('doc') || '')
  const [clauseResult, setClauseResult] = useState(null)
  const [history, setHistory] = useState([])
  const [categoryFilter, setCategoryFilter] = useState('all')
  const [collapsedEvidence, setCollapsedEvidence] = useState({})
  const [loading, setLoading] = useState(true)
  const [running, setRunning] = useState(false)
  const [confirmClearOpen, setConfirmClearOpen] = useState(false)
  const [clearing, setClearing] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  const loadForDoc = async (docId) => {
    if (!docId) {
      setClauseResult(null)
      setHistory([])
      return
    }
    setError('')
    try {
      const [anl, hist] = await Promise.all([
        analysisApi.getAnalysis(docId),
        analysisApi.getHistory(docId),
      ])
      setClauseResult(anl.clause_extraction || null)
      setHistory(hist.analyses || [])
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to fetch stored clause extraction.'))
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
    setCategoryFilter('all')
    setSearchParams(docId ? { doc: docId } : {})
    loadForDoc(docId)
  }

  const handleExtract = async (forceRefresh = false) => {
    if (!selectedDocId) return
    setRunning(true)
    setError('')
    setSuccess('')
    try {
      const res = await analysisApi.extractClauses(selectedDocId, { forceRefresh })
      setClauseResult(res)
      const hist = await analysisApi.getHistory(selectedDocId)
      setHistory(hist.analyses || [])
      setSuccess(
        forceRefresh
          ? 'Re-extracted legal clauses and saved a new analysis version.'
          : 'Legal clause extraction complete.',
      )
    } catch (err) {
      const msg = extractErrorMessage(err, 'Clause extraction failed.')
      setError(msg)
      toast.error(msg)
    } finally {
      setRunning(false)
    }
  }

  const handleConfirmClear = async () => {
    if (!selectedDocId) return
    setClearing(true)
    setError('')
    try {
      await analysisApi.deleteAnalysis(selectedDocId)
      setClauseResult(null)
      setHistory([])
      setConfirmClearOpen(false)
      setSuccess('Stored analysis cleared.')
      toast.success('Stored analysis cleared.')
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to clear stored analysis.'))
    } finally {
      setClearing(false)
    }
  }

  const toggleEvidence = (clauseId) => {
    setCollapsedEvidence((prev) => ({ ...prev, [clauseId]: !prev[clauseId] }))
  }

  const clauses = clauseResult?.clauses || []
  const visibleClauses =
    categoryFilter === 'all'
      ? clauses
      : clauses.filter((c) => c.category === categoryFilter)

  return (
    <div className="space-y-6">
      <PageHeader
        title="Legal Clause Extraction"
        description="Categorizes 10 core legal clause types with verified source quotes and page locators."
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
              onClick={() => handleExtract(false)}
            >
              {running ? 'Extracting…' : 'Extract Clauses'}
            </Button>

            <Button
              variant="secondary"
              size="sm"
              icon={RefreshCw}
              disabled={!selectedDocId || running}
              onClick={() => handleExtract(true)}
            >
              Re-run
            </Button>

            {clauseResult && (
              <Button
                variant="dangerSubtle"
                size="sm"
                icon={Trash2}
                onClick={() => setConfirmClearOpen(true)}
              >
                Clear
              </Button>
            )}
          </div>
        }
      />

      <StatusBanner type="error" message={error} onDismiss={() => setError('')} />
      <StatusBanner type="success" message={success} onDismiss={() => setSuccess('')} />

      {loading ? (
        <div className="space-y-4">
          <Skeleton className="h-32 w-full" />
          <Skeleton className="h-44 w-full" />
        </div>
      ) : !clauseResult ? (
        <EmptyState
          icon={FileCheck2}
          title="No clause extraction stored yet for the selected document."
          description="Click “Extract Clauses” to identify and categorize clauses with verified source citations."
          action={
            selectedDocId && (
              <Button
                variant="primary"
                size="sm"
                icon={Play}
                loading={running}
                onClick={() => handleExtract(false)}
              >
                Start Clause Extraction
              </Button>
            )
          }
        />
      ) : (
        <>
          <Card>
            <CardHeader
              title={`Category Coverage (${clauseResult.categories_found?.length || 0}/10 Observed)`}
              subtitle="Filter extracted clauses by category or review missing categories"
              action={
                <div className="flex flex-wrap items-center gap-3">
                  {history.length > 0 && (
                    <span className="inline-flex items-center gap-1.5 text-[14px] font-medium text-slate-500">
                      <History className="h-4 w-4" />
                      <span>{history.length} saved run(s)</span>
                    </span>
                  )}
                  {selectedDocId && (
                    <Link
                      to={`/documents/${selectedDocId}`}
                      className="inline-flex items-center gap-1.5 text-[14px] font-semibold text-[#0b57d0] hover:underline"
                    >
                      <span>View Source Document</span>
                      <ExternalLink className="h-3.5 w-3.5" />
                    </Link>
                  )}
                </div>
              }
            />
            <CardContent className="flex flex-wrap items-center gap-2.5 py-4">
              <button
                type="button"
                onClick={() => setCategoryFilter('all')}
                className={`rounded-full border px-3.5 py-1.5 text-[14px] font-semibold transition ${
                  categoryFilter === 'all'
                    ? 'border-[#0b57d0] bg-[#0b57d0] text-white'
                    : 'border-[#dde3ea] bg-white text-[#444746] hover:bg-[#f0f4f9]'
                }`}
              >
                All Observed ({clauses.length})
              </button>

              {(clauseResult.categories_found || []).map((cat) => (
                <button
                  key={cat}
                  type="button"
                  onClick={() => setCategoryFilter(categoryFilter === cat ? 'all' : cat)}
                  className={`rounded-full border px-3.5 py-1.5 text-[14px] font-semibold capitalize transition ${
                    categoryFilter === cat
                      ? 'border-[#0b57d0] bg-[#0b57d0] text-white'
                      : 'border-emerald-200 bg-emerald-50 text-emerald-800 hover:bg-emerald-100'
                  }`}
                >
                  {cat.replace(/_/g, ' ')}
                </button>
              ))}

              {(clauseResult.categories_not_found || []).map((cat) => (
                <span
                  key={cat}
                  className="rounded-full border border-slate-200 bg-slate-100/80 px-3.5 py-1.5 text-[14px] text-slate-500 capitalize"
                >
                  {cat.replace(/_/g, ' ')} (not observed)
                </span>
              ))}
            </CardContent>
          </Card>

          <div className="space-y-4">
            {visibleClauses.map((clause) => {
              const isCollapsed = Boolean(collapsedEvidence[clause.clause_id])
              return (
                <Card key={clause.clause_id} className="overflow-hidden">
                  <CardContent className="space-y-3.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge tone="indigo" className="capitalize">
                          {clause.category.replace(/_/g, ' ')}
                        </Badge>
                        <h3 className="text-[19px] font-semibold text-slate-900">{clause.title}</h3>
                      </div>
                      <div className="flex items-center gap-2 text-[14px] text-slate-500">
                        <span>
                          {clause.page_locator}
                          {clause.section_heading ? ` • ${clause.section_heading}` : ''}
                        </span>
                      </div>
                    </div>

                    <p className="text-[15.5px] leading-relaxed text-slate-700">
                      <strong className="font-semibold text-slate-900">AI Summary:</strong>{' '}
                      {clause.summary}
                    </p>

                    <div className="rounded-2xl border border-[#e1e6ef] bg-[#f8fafd]">
                      <button
                        type="button"
                        onClick={() => toggleEvidence(clause.clause_id)}
                        className="flex w-full items-center justify-between px-4 py-3 text-left text-[13px] font-semibold tracking-wider text-slate-600 uppercase"
                      >
                        <span>Verified Source Excerpt [{clause.source_id}]</span>
                        {isCollapsed ? (
                          <ChevronDown className="h-4 w-4" />
                        ) : (
                          <ChevronUp className="h-4 w-4" />
                        )}
                      </button>
                      {!isCollapsed && (
                        <div className="border-t border-slate-200/80 bg-white/70 px-4 py-3.5 text-[15px] leading-relaxed text-slate-700 italic">
                          “{clause.supporting_text}”
                        </div>
                      )}
                    </div>
                  </CardContent>
                </Card>
              )
            })}
          </div>

          <LegalDisclaimer text={clauseResult.legal_disclaimer} />
        </>
      )}

      <ConfirmDialog
        open={confirmClearOpen}
        onClose={() => setConfirmClearOpen(false)}
        onConfirm={handleConfirmClear}
        loading={clearing}
        title="Clear stored analyses?"
        confirmLabel="Clear Analysis"
        message="Clear all stored clause extraction and risk screening runs for this document?"
      />
    </div>
  )
}
