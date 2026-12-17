import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { FileCheck2, History, Play, RefreshCw, Trash2 } from 'lucide-react'
import { LegalDisclaimer, StatusBanner } from '../components/StatusBanner'
import { analysisApi, documentsApi, extractErrorMessage } from '../services/api'

export function ClauseAnalysisPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const [documents, setDocuments] = useState([])
  const [selectedDocId, setSelectedDocId] = useState(searchParams.get('doc') || '')
  const [clauseResult, setClauseResult] = useState(null)
  const [history, setHistory] = useState([])
  const [categoryFilter, setCategoryFilter] = useState('all')
  const [loading, setLoading] = useState(true)
  const [running, setRunning] = useState(false)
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
      setError(extractErrorMessage(err, 'Clause extraction failed.'))
    } finally {
      setRunning(false)
    }
  }

  const handleClearAnalysis = async () => {
    if (!selectedDocId || !window.confirm('Clear stored analysis runs for this document?')) return
    setError('')
    try {
      await analysisApi.deleteAnalysis(selectedDocId)
      setClauseResult(null)
      setHistory([])
      setSuccess('Stored analysis cleared.')
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to clear stored analysis.'))
    }
  }

  const clauses = clauseResult?.clauses || []
  const visibleClauses =
    categoryFilter === 'all'
      ? clauses
      : clauses.filter((c) => c.category === categoryFilter)

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Legal Clause Extraction
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Categorizes 10 core legal clause types with verified source quotes and page locators.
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
            onClick={() => handleExtract(false)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
          >
            <Play className="h-3.5 w-3.5" />
            <span>{running ? 'Extracting…' : 'Extract Clauses'}</span>
          </button>

          <button
            type="button"
            disabled={!selectedDocId || running}
            onClick={() => handleExtract(true)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-60"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${running ? 'animate-spin' : ''}`} />
            <span>Re-run</span>
          </button>

          {clauseResult && (
            <button
              type="button"
              onClick={handleClearAnalysis}
              className="inline-flex items-center gap-1.5 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-semibold text-rose-700 hover:bg-rose-100"
            >
              <Trash2 className="h-3.5 w-3.5" />
              <span>Clear</span>
            </button>
          )}
        </div>
      </div>

      <StatusBanner type="error" message={error} onDismiss={() => setError('')} />
      <StatusBanner type="success" message={success} onDismiss={() => setSuccess('')} />

      {!clauseResult ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-10 text-center">
          <FileCheck2 className="mx-auto h-8 w-8 text-slate-400" />
          <p className="mt-3 text-sm font-medium text-slate-700">
            No clause extraction stored yet for the selected document.
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Click “Extract Clauses” to identify and categorize clauses with supporting citations.
          </p>
        </div>
      ) : (
        <>
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <h2 className="text-sm font-semibold text-slate-900">
                  Categories Found ({clauseResult.categories_found?.length || 0}/10)
                </h2>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {(clauseResult.categories_found || []).map((cat) => (
                    <button
                      key={cat}
                      type="button"
                      onClick={() => setCategoryFilter(categoryFilter === cat ? 'all' : cat)}
                      className={`rounded-full px-2.5 py-0.5 text-xs font-semibold capitalize ${
                        categoryFilter === cat
                          ? 'bg-indigo-600 text-white'
                          : 'bg-emerald-50 text-emerald-700 hover:bg-emerald-100'
                      }`}
                    >
                      {cat.replace('_', ' ')}
                    </button>
                  ))}
                  {(clauseResult.categories_not_found || []).map((cat) => (
                    <span
                      key={cat}
                      className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs text-slate-500 capitalize"
                    >
                      {cat.replace('_', ' ')} (not observed)
                    </span>
                  ))}
                </div>
              </div>
              {history.length > 0 && (
                <div className="flex items-center gap-1.5 text-xs text-slate-500">
                  <History className="h-4 w-4" />
                  <span>{history.length} saved run(s)</span>
                </div>
              )}
            </div>
          </div>

          <div className="space-y-4">
            {visibleClauses.map((clause) => (
              <div
                key={clause.clause_id}
                className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="rounded-md bg-indigo-50 px-2.5 py-0.5 text-xs font-semibold text-indigo-700 capitalize">
                      {clause.category.replace('_', ' ')}
                    </span>
                    <h3 className="text-base font-semibold text-slate-900">{clause.title}</h3>
                  </div>
                  <span className="text-xs font-medium text-slate-500">
                    {clause.page_locator}
                    {clause.section_heading ? ` • ${clause.section_heading}` : ''}
                  </span>
                </div>
                <p className="mt-2 text-sm text-slate-700">
                  <strong className="text-slate-900">AI Summary:</strong> {clause.summary}
                </p>
                <div className="mt-3 rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700">
                  <p className="mb-1 font-semibold text-slate-600 uppercase">
                    Verified Source Excerpt [{clause.source_id}]
                  </p>
                  <p className="leading-relaxed italic">“{clause.supporting_text}”</p>
                </div>
              </div>
            ))}
          </div>

          <LegalDisclaimer text={clauseResult.legal_disclaimer} />
        </>
      )}
    </div>
  )
}
