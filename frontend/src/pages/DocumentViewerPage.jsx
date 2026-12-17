import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  ArrowLeft,
  Download,
  FileCheck2,
  FileText,
  MessageSquareText,
  Search,
  ShieldAlert,
} from 'lucide-react'
import { StatusBanner } from '../components/StatusBanner'
import { documentsApi, extractErrorMessage, triggerBlobDownload } from '../services/api'

export function DocumentViewerPage() {
  const { documentId } = useParams()
  const [docMeta, setDocMeta] = useState(null)
  const [chunks, setChunks] = useState([])
  const [pdfPreviewUrl, setPdfPreviewUrl] = useState('')
  const [textPreview, setTextPreview] = useState('')
  const [chunkFilter, setChunkFilter] = useState('')
  const [showRaw, setShowRaw] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    let createdUrl = ''

    const loadViewer = async () => {
      setLoading(true)
      setError('')
      setPdfPreviewUrl('')
      setTextPreview('')
      try {
        const [meta, chunkRes] = await Promise.all([
          documentsApi.get(documentId),
          documentsApi.getChunks(documentId),
        ])
        if (!active) return
        setDocMeta(meta)
        setChunks(chunkRes.chunks || [])

        if (meta.file_type === 'pdf') {
          const blob = await documentsApi.fetchFileBlob(documentId, { download: false })
          if (!active) return
          createdUrl = URL.createObjectURL(blob)
          setPdfPreviewUrl(createdUrl)
        } else if (meta.file_type === 'txt') {
          const blob = await documentsApi.fetchFileBlob(documentId, { download: false })
          if (!active) return
          const txt = await blob.text()
          if (active) setTextPreview(txt)
        }
      } catch (err) {
        if (active) {
          setError(extractErrorMessage(err, 'Failed to load document viewer.'))
        }
      } finally {
        if (active) setLoading(false)
      }
    }

    loadViewer()
    return () => {
      active = false
      if (createdUrl) URL.revokeObjectURL(createdUrl)
    }
  }, [documentId])

  const handleDownloadOriginal = async () => {
    if (!docMeta) return
    try {
      const blob = await documentsApi.fetchFileBlob(docMeta.document_id, { download: true })
      triggerBlobDownload(blob, docMeta.filename)
    } catch (err) {
      setError(extractErrorMessage(err, 'Unable to download document file.'))
    }
  }

  const filteredChunks = chunks.filter((chunk) => {
    if (!chunkFilter.trim()) return true
    const q = chunkFilter.trim().toLowerCase()
    return (
      chunk.text.toLowerCase().includes(q) ||
      (chunk.section_heading || '').toLowerCase().includes(q) ||
      chunk.page_locator.toLowerCase().includes(q)
    )
  })

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <Link
            to="/documents"
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-indigo-600 hover:underline"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            <span>Back to Document Library</span>
          </Link>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-slate-900">
            {docMeta?.filename || 'Document Viewer'}
          </h1>
          {docMeta && (
            <p className="mt-1 text-xs text-slate-500">
              ID: <code>{docMeta.document_id}</code> • {docMeta.file_type.toUpperCase()} •{' '}
              {docMeta.total_chunks} indexed chunks •{' '}
              {docMeta.has_reliable_pagination
                ? `${docMeta.total_pages} pages`
                : 'Unpaginated (paragraph locators)'}
            </p>
          )}
        </div>

        {docMeta && (
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={handleDownloadOriginal}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              <Download className="h-3.5 w-3.5" />
              <span>Download Original</span>
            </button>
            <Link
              to={`/chat?doc=${docMeta.document_id}`}
              className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
            >
              <MessageSquareText className="h-3.5 w-3.5" />
              <span>Chat</span>
            </Link>
            <Link
              to={`/analysis/clauses?doc=${docMeta.document_id}`}
              className="inline-flex items-center gap-1.5 rounded-lg bg-sky-50 px-3.5 py-2 text-xs font-semibold text-sky-800 hover:bg-sky-100"
            >
              <FileCheck2 className="h-3.5 w-3.5" />
              <span>Clauses</span>
            </Link>
            <Link
              to={`/analysis/risks?doc=${docMeta.document_id}`}
              className="inline-flex items-center gap-1.5 rounded-lg bg-amber-50 px-3.5 py-2 text-xs font-semibold text-amber-800 hover:bg-amber-100"
            >
              <ShieldAlert className="h-3.5 w-3.5" />
              <span>Risks</span>
            </Link>
          </div>
        )}
      </div>

      <StatusBanner type="error" message={error} onDismiss={() => setError('')} />

      {loading ? (
        <div className="rounded-xl border border-slate-200 bg-white p-10 text-center text-sm text-slate-500">
          Loading document preview and indexed chunks…
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          {/* Left: File preview */}
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs lg:col-span-6">
            <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-900">
              <FileText className="h-4 w-4 text-indigo-600" />
              <span>Original Document Preview</span>
            </h2>
            {pdfPreviewUrl ? (
              <iframe
                title="PDF Preview"
                src={pdfPreviewUrl}
                className="h-[640px] w-full rounded-lg border border-slate-200"
              />
            ) : textPreview ? (
              <pre className="h-[640px] overflow-auto rounded-lg border border-slate-200 bg-slate-50 p-4 font-mono text-xs leading-relaxed whitespace-pre-wrap text-slate-800">
                {textPreview}
              </pre>
            ) : (
              <div className="flex h-[320px] flex-col items-center justify-center rounded-lg border border-dashed border-slate-200 bg-slate-50 p-6 text-center">
                <FileText className="h-8 w-8 text-slate-400" />
                <p className="mt-2 text-sm font-medium text-slate-700">
                  Inline binary preview is not available for DOCX files.
                </p>
                <p className="mt-1 text-xs text-slate-500">
                  Inspect extracted paragraphs in the indexed chunks panel or download the original
                  file.
                </p>
              </div>
            )}
          </div>

          {/* Right: Indexed Chunks */}
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs lg:col-span-6">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-slate-900">
                Indexed Chunks ({filteredChunks.length})
              </h2>
              <label className="flex items-center gap-1.5 text-xs text-slate-600">
                <input
                  type="checkbox"
                  checked={showRaw}
                  onChange={(e) => setShowRaw(e.target.checked)}
                  className="rounded border-slate-300 text-indigo-600"
                />
                <span>Show raw source text</span>
              </label>
            </div>

            <div className="relative mb-3">
              <Search className="absolute top-2.5 left-3 h-4 w-4 text-slate-400" />
              <input
                type="text"
                value={chunkFilter}
                onChange={(e) => setChunkFilter(e.target.value)}
                placeholder="Search inside chunks, headings, or locators…"
                className="w-full rounded-lg border border-slate-300 py-2 pr-3 pl-9 text-xs focus:border-indigo-500 focus:outline-none"
              />
            </div>

            <div className="max-h-[590px] space-y-3 overflow-y-auto pr-1">
              {filteredChunks.map((chunk) => (
                <div
                  key={chunk.chunk_id}
                  className="rounded-lg border border-slate-200 bg-slate-50/70 p-3.5"
                >
                  <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-[11px] font-semibold">
                    <span className="rounded bg-indigo-50 px-2 py-0.5 text-indigo-700">
                      Chunk #{chunk.chunk_index + 1} • {chunk.page_locator}
                    </span>
                    {chunk.section_heading && (
                      <span className="rounded bg-slate-200 px-2 py-0.5 text-slate-700">
                        {chunk.section_heading}
                      </span>
                    )}
                  </div>
                  <p className="text-xs leading-relaxed whitespace-pre-wrap text-slate-800">
                    {showRaw && chunk.raw_text ? chunk.raw_text : chunk.text}
                  </p>
                </div>
              ))}
              {filteredChunks.length === 0 && (
                <p className="py-8 text-center text-xs text-slate-500">
                  No indexed chunks match your filter.
                </p>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
