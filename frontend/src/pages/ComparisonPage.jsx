import { useEffect, useState } from 'react'
import { ArrowLeftRight, GitCompare, Play, Trash2 } from 'lucide-react'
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
import { comparisonsApi, documentsApi, extractErrorMessage } from '../services/api'

const CHANGE_TONE = {
  added: 'emerald',
  removed: 'rose',
  modified: 'amber',
}

export function ComparisonPage() {
  const toast = useToast()
  const [documents, setDocuments] = useState([])
  const [comparisons, setComparisons] = useState([])
  const [docAId, setDocAId] = useState('')
  const [docBId, setDocBId] = useState('')
  const [activeCmp, setActiveCmp] = useState(null)
  const [loading, setLoading] = useState(true)
  const [running, setRunning] = useState(false)
  const [confirmCmp, setConfirmCmp] = useState(null)
  const [deleting, setDeleting] = useState(false)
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

  const handleSwap = () => {
    setDocAId(docBId)
    setDocBId(docAId)
  }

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
      const msg = extractErrorMessage(err, 'Contract comparison failed.')
      setError(msg)
      toast.error(msg)
    } finally {
      setRunning(false)
    }
  }

  const handleConfirmDelete = async () => {
    if (!confirmCmp) return
    setDeleting(true)
    setError('')
    try {
      await comparisonsApi.delete(confirmCmp.comparison_id)
      const remaining = comparisons.filter((c) => c.comparison_id !== confirmCmp.comparison_id)
      setComparisons(remaining)
      if (activeCmp?.comparison_id === confirmCmp.comparison_id) {
        setActiveCmp(remaining[0] || null)
      }
      setConfirmCmp(null)
      setSuccess('Comparison deleted.')
      toast.success('Comparison deleted.')
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to delete comparison.'))
    } finally {
      setDeleting(false)
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Contract Comparison"
        description="Compare two contract drafts side-by-side while strictly separating observed differences from AI interpretation."
      />

      <StatusBanner type="error" message={error} onDismiss={() => setError('')} />
      <StatusBanner type="success" message={success} onDismiss={() => setSuccess('')} />

      <Card>
        <CardContent>
          <form
            onSubmit={handleCompare}
            className="grid gap-4 md:grid-cols-[1fr_auto_1fr_auto] md:items-end"
          >
            <Select
              id="cmp-doc-a"
              label="Contract A (Baseline)"
              value={docAId}
              onChange={(e) => setDocAId(e.target.value)}
              disabled={loading}
            >
              <option value="">Select Contract A…</option>
              {documents.map((d) => (
                <option key={d.document_id} value={d.document_id}>
                  {d.filename}
                </option>
              ))}
            </Select>

            <div className="flex justify-center pb-0.5">
              <Button
                type="button"
                variant="secondary"
                size="sm"
                icon={ArrowLeftRight}
                onClick={handleSwap}
                disabled={!docAId || !docBId}
                aria-label="Swap Contract A and Contract B"
              >
                Swap
              </Button>
            </div>

            <Select
              id="cmp-doc-b"
              label="Contract B (Revised)"
              value={docBId}
              onChange={(e) => setDocBId(e.target.value)}
              disabled={loading}
            >
              <option value="">Select Contract B…</option>
              {documents.map((d) => (
                <option key={d.document_id} value={d.document_id}>
                  {d.filename}
                </option>
              ))}
            </Select>

            <Button
              type="submit"
              variant="primary"
              size="md"
              loading={running}
              disabled={running || documents.length < 2}
              icon={Play}
            >
              {running ? 'Comparing…' : 'Compare Contracts'}
            </Button>
          </form>
        </CardContent>
      </Card>

      <div className="grid gap-6 lg:grid-cols-12">
        {/* Saved Comparisons sidebar */}
        <Card className="h-fit lg:col-span-4">
          <CardHeader title={`Saved Comparisons (${comparisons.length})`} />
          <CardContent className="p-3.5">
            {loading ? (
              <div className="space-y-2">
                <Skeleton className="h-14" />
                <Skeleton className="h-14" />
              </div>
            ) : comparisons.length === 0 ? (
              <p className="py-4 text-center text-[14.5px] text-slate-500">No comparisons run yet.</p>
            ) : (
              <ul className="space-y-2.5">
                {comparisons.map((cmp) => {
                  const isActive = activeCmp?.comparison_id === cmp.comparison_id
                  return (
                    <li
                      key={cmp.comparison_id}
                      className={`flex items-center justify-between gap-2 rounded-2xl border p-3.5 text-[14.5px] transition ${
                        isActive
                          ? 'border-[#c2d4f8] bg-[#d3e3fd]/65 text-[#041e49]'
                          : 'border-[#e1e6ef] bg-[#f8fafd] hover:bg-[#f0f4f9]'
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
                        <p className="mt-1 text-[13px] text-slate-500">
                          +{cmp.added_count} added • -{cmp.removed_count} removed • ~
                          {cmp.modified_count} modified
                        </p>
                      </button>
                      <button
                        type="button"
                        onClick={() => setConfirmCmp(cmp)}
                        className="rounded-md p-1.5 text-slate-400 hover:bg-white hover:text-rose-600"
                        aria-label="Delete comparison"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </li>
                  )
                })}
              </ul>
            )}
          </CardContent>
        </Card>

        {/* Active Side-by-Side Detail */}
        <div className="space-y-5 lg:col-span-8">
          {!activeCmp ? (
            <EmptyState
              icon={GitCompare}
              title="Select two contracts to compare"
              description="Compare baseline and revised documents to review clause additions, removals, modifications, and dual source evidence."
            />
          ) : (
            <>
              <Card>
                <CardHeader
                  title={`${activeCmp.document_a_filename} vs. ${activeCmp.document_b_filename}`}
                  action={
                    <div className="flex flex-wrap gap-1.5">
                      <Badge tone="emerald">Added: {activeCmp.added_count}</Badge>
                      <Badge tone="rose">Removed: {activeCmp.removed_count}</Badge>
                      <Badge tone="amber">Modified: {activeCmp.modified_count}</Badge>
                    </div>
                  }
                />
                <CardContent className="space-y-4">
                  <p className="text-[15.5px] leading-relaxed text-slate-700">{activeCmp.summary}</p>

                  {(activeCmp.differences || []).length > 0 && (
                    <div className="overflow-x-auto rounded-xl border border-slate-200">
                      <table className="min-w-full divide-y divide-slate-200 text-left text-[14.5px]">
                        <thead className="bg-slate-50/80 text-[13px] font-semibold text-slate-500 uppercase">
                          <tr>
                            <th className="px-4 py-3">Clause / Change</th>
                            <th className="px-4 py-3">Status</th>
                            <th className="px-4 py-3">Area</th>
                            <th className="px-4 py-3">Evidence Refs</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100">
                          {activeCmp.differences.map((d) => (
                            <tr key={d.diff_id}>
                              <td className="px-4 py-3 font-medium text-slate-900">{d.title}</td>
                              <td className="px-4 py-3">
                                <Badge tone={CHANGE_TONE[d.change_type] || 'neutral'} className="uppercase">
                                  {d.change_type}
                                </Badge>
                              </td>
                              <td className="px-4 py-3 text-slate-600 capitalize">
                                {d.focus_area.replace(/_/g, ' ')}
                              </td>
                              <td className="px-4 py-3 font-mono text-[13px] text-slate-500">
                                {d.contract_a_evidence?.page_locator || '—'} /{' '}
                                {d.contract_b_evidence?.page_locator || '—'}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </CardContent>
              </Card>

              {(activeCmp.differences || []).map((diff) => (
                <Card key={diff.diff_id}>
                  <CardContent className="space-y-4">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge tone={CHANGE_TONE[diff.change_type] || 'neutral'} className="uppercase">
                        {diff.change_type}
                      </Badge>
                      <Badge tone="neutral" className="capitalize">
                        {diff.focus_area.replace(/_/g, ' ')}
                      </Badge>
                      <h3 className="text-[18px] font-bold text-slate-900">{diff.title}</h3>
                    </div>

                    <div className="space-y-3 text-[15.5px] leading-relaxed">
                      <div className="rounded-2xl border border-[#e1e6ef] bg-[#f8fafd] p-4">
                        <p className="text-[#1f1f1f]">
                          <strong className="font-semibold text-[#1f1f1f]">
                            Observed Difference:
                          </strong>{' '}
                          {diff.observed_difference}
                        </p>
                      </div>
                      <div className="rounded-2xl border border-[#d3e3fd] bg-[#e8f0fe]/60 p-4">
                        <p className="text-[#041e49]">
                          <strong className="font-semibold text-[#0b57d0]">
                            AI Interpretation (Not Legal Advice):
                          </strong>{' '}
                          {diff.ai_interpretation}
                        </p>
                      </div>
                    </div>

                    <div className="grid gap-3.5 sm:grid-cols-2">
                      <div className="rounded-xl border border-slate-200 bg-white p-4 text-[14.5px]">
                        <p className="mb-1.5 font-semibold text-slate-800">
                          Contract A Evidence{' '}
                          <span className="font-normal text-slate-500">
                            {diff.contract_a_evidence
                              ? `[${diff.contract_a_evidence.source_id}] • ${diff.contract_a_evidence.page_locator}`
                              : '(Not present in A)'}
                          </span>
                        </p>
                        <p className="leading-relaxed text-slate-600 italic">
                          {diff.contract_a_evidence?.supporting_text ||
                            diff.contract_a_text ||
                            'No matching clause excerpt in Contract A.'}
                        </p>
                      </div>
                      <div className="rounded-xl border border-slate-200 bg-white p-4 text-[14.5px]">
                        <p className="mb-1.5 font-semibold text-slate-800">
                          Contract B Evidence{' '}
                          <span className="font-normal text-slate-500">
                            {diff.contract_b_evidence
                              ? `[${diff.contract_b_evidence.source_id}] • ${diff.contract_b_evidence.page_locator}`
                              : '(Not present in B)'}
                          </span>
                        </p>
                        <p className="leading-relaxed text-slate-600 italic">
                          {diff.contract_b_evidence?.supporting_text ||
                            diff.contract_b_text ||
                            'No matching clause excerpt in Contract B.'}
                        </p>
                      </div>
                    </div>
                  </CardContent>
                </Card>
              ))}

              <LegalDisclaimer text={activeCmp.legal_disclaimer} />
            </>
          )}
        </div>
      </div>

      <ConfirmDialog
        open={Boolean(confirmCmp)}
        onClose={() => setConfirmCmp(null)}
        onConfirm={handleConfirmDelete}
        loading={deleting}
        title="Delete saved comparison?"
        confirmLabel="Delete Comparison"
        message={
          confirmCmp
            ? `Delete comparison "${confirmCmp.document_a_filename} ↔ ${confirmCmp.document_b_filename}" permanently?`
            : ''
        }
      />
    </div>
  )
}
