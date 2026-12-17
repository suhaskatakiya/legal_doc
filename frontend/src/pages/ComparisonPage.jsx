import { useEffect, useState } from 'react'
import { GitCompare, Play, Trash2 } from 'lucide-react'
import { LegalDisclaimer, StatusBanner } from '../components/StatusBanner'
import { comparisonsApi, documentsApi, extractErrorMessage } from '../services/api'

const CHANGE_BADGE = {
  added: 'bg-emerald-100 text-emerald-800',
  removed: 'bg-rose-100 text-rose-800',
  modified: 'bg-amber-100 text-amber-800',
}

export function ComparisonPage() {
  const [documents, setDocuments] = useState([])
  const [comparisons, setComparisons] = useState([])
  const [docAId, setDocAId] = useState('')
  const [docBId, setDocBId] = useState('')
  const [activeCmp, setActiveCmp] = useState(null)
  const [loading, setLoading] = useState(true)
  const [running, setRunning] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  useEffect(() => {
    let active = true
    Promise.all([documentsApi.list(), comparisonsApi.list()])
      .then(([docsRes, cmpRes]) => {
        if (!active) return
        const docs = docsRes.documents || []
        const cmps = cmpRes.comparisons || []
        setDocuments(docs)
        setComparisons(cmps)
        if (docs.length >= 2) {
          setDocAId(docs[0].document_id)
          setDocBId(docs[1].document_id)
        } else if (docs.length === 1) {
          setDocAId(docs[0].document_id)
        }
        if (cmps.length > 0) {
          setActiveCmp(cmps[0])
        }
      })
      .catch((err) => {
        if (active) setError(extractErrorMessage(err, 'Failed to load contract comparisons.'))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [])

  const handleCompare = async (e) => {
    e.preventDefault()
    if (!docAId || !docBId) {
      setError('Select two documents to compare.')
      return
    }
    if (docAId === docBId) {
      setError('Contract A and Contract B must be two different uploaded documents.')
      return
    }
    setRunning(true)
    setError('')
    setSuccess('')
    try {
      const created = await comparisonsApi.compare({
        documentAId: docAId,
        documentBId: docBId,
      })
      setActiveCmp(created)
      setComparisons((prev) => [created, ...prev])
      setSuccess('Contract comparison completed with side-by-side verified evidence.')
    } catch (err) {
      setError(extractErrorMessage(err, 'Contract comparison failed.'))
    } finally {
      setRunning(false)
    }
  }

  const handleDelete = async (cmpId) => {
    if (!window.confirm('Delete this saved comparison?')) return
    setError('')
    try {
      await comparisonsApi.delete(cmpId)
      const remaining = comparisons.filter((c) => c.comparison_id !== cmpId)
      setComparisons(remaining)
      if (activeCmp?.comparison_id === cmpId) {
        setActiveCmp(remaining[0] || null)
      }
      setSuccess('Comparison deleted.')
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to delete comparison.'))
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">Contract Comparison</h1>
        <p className="mt-1 text-sm text-slate-600">
          Compare two contracts side-by-side. Observed text differences are separated from AI
          interpretation.
        </p>
      </div>

      <StatusBanner type="error" message={error} onDismiss={() => setError('')} />
      <StatusBanner type="success" message={success} onDismiss={() => setSuccess('')} />

      <form
        onSubmit={handleCompare}
        className="grid gap-4 rounded-xl border border-slate-200 bg-white p-5 shadow-xs sm:grid-cols-3 sm:items-end"
      >
        <div>
          <label className="block text-xs font-semibold text-slate-700">Contract A (Baseline)</label>
          <select
            value={docAId}
            onChange={(e) => setDocAId(e.target.value)}
            disabled={loading}
            className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
          >
            <option value="">Select Contract A…</option>
            {documents.map((d) => (
              <option key={d.document_id} value={d.document_id}>
                {d.filename}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-700">Contract B (Revised)</label>
          <select
            value={docBId}
            onChange={(e) => setDocBId(e.target.value)}
            disabled={loading}
            className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
          >
            <option value="">Select Contract B…</option>
            {documents.map((d) => (
              <option key={d.document_id} value={d.document_id}>
                {d.filename}
              </option>
            ))}
          </select>
        </div>

        <button
          type="submit"
          disabled={running || documents.length < 2}
          className="inline-flex items-center justify-center gap-2 rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60"
        >
          <Play className="h-4 w-4" />
          <span>{running ? 'Comparing…' : 'Compare Contracts'}</span>
        </button>
      </form>

      <div className="grid gap-6 lg:grid-cols-12">
        {/* Saved Comparisons sidebar */}
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs lg:col-span-4">
          <h2 className="mb-3 text-xs font-semibold tracking-wide text-slate-600 uppercase">
            Saved Comparisons ({comparisons.length})
          </h2>
          {comparisons.length === 0 ? (
            <p className="text-xs text-slate-500">No comparisons run yet.</p>
          ) : (
            <ul className="space-y-2">
              {comparisons.map((cmp) => (
                <li
                  key={cmp.comparison_id}
                  className={`flex items-center justify-between gap-2 rounded-lg border p-3 text-xs ${
                    activeCmp?.comparison_id === cmp.comparison_id
                      ? 'border-indigo-300 bg-indigo-50'
                      : 'border-slate-200 hover:bg-slate-50'
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => setActiveCmp(cmp)}
                    className="min-w-0 flex-1 text-left"
                  >
                    <p className="truncate font-semibold text-slate-900">
                      {cmp.document_a_filename} ↔ {cmp.document_b_filename}
                    </p>
                    <p className="mt-0.5 text-[11px] text-slate-500">
                      +{cmp.added_count} added • -{cmp.removed_count} removed • ~
                      {cmp.modified_count} modified
                    </p>
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDelete(cmp.comparison_id)}
                    className="rounded p-1 text-slate-400 hover:text-rose-600"
                    aria-label="Delete comparison"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>

        {/* Active Side-by-Side Detail */}
        <div className="space-y-4 lg:col-span-8">
          {!activeCmp ? (
            <div className="rounded-xl border border-dashed border-slate-300 bg-white p-10 text-center">
              <GitCompare className="mx-auto h-8 w-8 text-slate-400" />
              <p className="mt-3 text-sm font-medium text-slate-700">
                Select two documents above to run a side-by-side comparison.
              </p>
            </div>
          ) : (
            <>
              <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="text-base font-bold text-slate-900">
                    {activeCmp.document_a_filename} vs. {activeCmp.document_b_filename}
                  </h2>
                  <div className="flex gap-2 text-xs font-semibold">
                    <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 text-emerald-800">
                      Added: {activeCmp.added_count}
                    </span>
                    <span className="rounded-full bg-rose-100 px-2.5 py-0.5 text-rose-800">
                      Removed: {activeCmp.removed_count}
                    </span>
                    <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-amber-800">
                      Modified: {activeCmp.modified_count}
                    </span>
                  </div>
                </div>
                <p className="mt-3 text-sm text-slate-700">{activeCmp.summary}</p>
              </div>

              {(activeCmp.differences || []).map((diff) => (
                <div
                  key={diff.diff_id}
                  className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
                >
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={`rounded-full px-2.5 py-0.5 text-xs font-semibold uppercase ${
                        CHANGE_BADGE[diff.change_type] || 'bg-slate-100 text-slate-700'
                      }`}
                    >
                      {diff.change_type}
                    </span>
                    <span className="rounded bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-600 capitalize">
                      {diff.focus_area.replace(/_/g, ' ')}
                    </span>
                    <h3 className="text-sm font-bold text-slate-900">{diff.title}</h3>
                  </div>

                  <div className="mt-3 space-y-2 text-sm">
                    <p className="text-slate-800">
                      <strong>Observed Difference:</strong> {diff.observed_difference}
                    </p>
                    <p className="text-indigo-900">
                      <strong>AI Interpretation (Not Legal Advice):</strong> {diff.ai_interpretation}
                    </p>
                  </div>

                  <div className="mt-4 grid gap-3 sm:grid-cols-2">
                    <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs">
                      <p className="mb-1 font-semibold text-slate-700">
                        Contract A Evidence{' '}
                        {diff.contract_a_evidence
                          ? `[${diff.contract_a_evidence.source_id}] • ${diff.contract_a_evidence.page_locator}`
                          : '(Not present in A)'}
                      </p>
                      <p className="italic text-slate-600">
                        {diff.contract_a_evidence?.supporting_text ||
                          diff.contract_a_text ||
                          'No matching clause excerpt in Contract A.'}
                      </p>
                    </div>
                    <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs">
                      <p className="mb-1 font-semibold text-slate-700">
                        Contract B Evidence{' '}
                        {diff.contract_b_evidence
                          ? `[${diff.contract_b_evidence.source_id}] • ${diff.contract_b_evidence.page_locator}`
                          : '(Not present in B)'}
                      </p>
                      <p className="italic text-slate-600">
                        {diff.contract_b_evidence?.supporting_text ||
                          diff.contract_b_text ||
                          'No matching clause excerpt in Contract B.'}
                      </p>
                    </div>
                  </div>
                </div>
              ))}

              <LegalDisclaimer text={activeCmp.legal_disclaimer} />
            </>
          )}
        </div>
      </div>
    </div>
  )
}
