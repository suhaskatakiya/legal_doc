import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  ArrowLeft,
  Copy,
  Download,
  FileCheck2,
  FileText,
  MessageSquareText,
  ShieldAlert,
} from 'lucide-react'
import { StatusBanner } from '../components/StatusBanner'
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  FileTypeBadge,
  PageHeader,
  SearchInput,
  Skeleton,
} from '../components/ui'
import { useToast } from '../hooks/useToast'
import { documentsApi, extractErrorMessage, triggerBlobDownload } from '../services/api'

export function DocumentViewerPage() {
  const { documentId } = useParams()
  const toast = useToast()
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
      toast.error(extractErrorMessage(err, 'Unable to download document file.'))
    }
  }

  const handleCopyExcerpt = async (text) => {
    try {
      await navigator.clipboard.writeText(text)
      toast.success('Chunk excerpt copied to clipboard.')
    } catch {
      toast.error('Clipboard copy unavailable in this browser context.')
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
      <PageHeader
        backLink={
          <Link
            to="/documents"
            className="inline-flex items-center gap-1.5 text-[14.5px] font-semibold text-[#0b57d0] hover:underline"
          >
            <ArrowLeft className="h-4 w-4" />
            <span>Back to Document Library</span>
          </Link>
        }
        title={docMeta?.filename || 'Document Viewer'}
        badge={docMeta && <FileTypeBadge fileType={docMeta.file_type} />}
        description={
          docMeta
            ? `ID: ${docMeta.document_id} • ${docMeta.total_chunks} indexed chunks • ${
                docMeta.has_reliable_pagination
                  ? `${docMeta.total_pages} pages`
                  : 'Unpaginated (paragraph locators)'
              }`
            : ''
        }
        actions={
          docMeta && (
            <>
              <Button
                variant="secondary"
                size="sm"
                icon={Download}
                onClick={handleDownloadOriginal}
              >
                Download Original
              </Button>
              <Link to={`/chat?doc=${docMeta.document_id}`}>
                <Button variant="primary" size="sm" icon={MessageSquareText}>
                  Chat
                </Button>
              </Link>
              <Link to={`/analysis/clauses?doc=${docMeta.document_id}`}>
                <Button variant="secondary" size="sm" icon={FileCheck2}>
                  Clauses
                </Button>
              </Link>
              <Link to={`/analysis/risks?doc=${docMeta.document_id}`}>
                <Button variant="secondary" size="sm" icon={ShieldAlert}>
                  Risks
                </Button>
              </Link>
            </>
          )
        }
      />

      <StatusBanner type="error" message={error} onDismiss={() => setError('')} />

      {loading ? (
        <div className="grid gap-6 lg:grid-cols-12">
          <Skeleton className="h-[580px] lg:col-span-6" />
          <Skeleton className="h-[580px] lg:col-span-6" />
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          {/* Left: File preview */}
          <Card className="overflow-hidden lg:col-span-6">
            <CardHeader
              title="Original Document Preview"
              subtitle={docMeta ? `${(docMeta.file_size_bytes / 1024).toFixed(1)} KB source file` : ''}
            />
            <CardContent className="p-4">
              {pdfPreviewUrl ? (
                <iframe
                  title="PDF Preview"
                  src={pdfPreviewUrl}
                  className="h-[640px] w-full rounded-lg border border-slate-200 bg-slate-50"
                />
              ) : textPreview ? (
                <pre className="h-[640px] overflow-auto rounded-lg border border-slate-200 bg-slate-50/80 p-5 font-mono text-[14px] leading-relaxed whitespace-pre-wrap text-slate-800">
                  {textPreview}
                </pre>
              ) : (
                <div className="flex h-[360px] flex-col items-center justify-center rounded-xl border border-dashed border-slate-200 bg-slate-50/70 p-6 text-center">
                  <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-white text-slate-500 shadow-2xs ring-1 ring-slate-200">
                    <FileText className="h-6 w-6" />
                  </div>
                  <p className="mt-3 text-[16.5px] font-semibold text-slate-800">
                    Inline binary preview is not available for DOCX files.
                  </p>
                  <p className="mt-1.5 max-w-sm text-[14.5px] text-slate-500">
                    Inspect extracted paragraphs in the indexed chunks panel or download the
                    original document.
                  </p>
                  <Button
                    variant="secondary"
                    size="sm"
                    icon={Download}
                    onClick={handleDownloadOriginal}
                    className="mt-4"
                  >
                    Download Original DOCX
                  </Button>
                </div>
              )}
            </CardContent>
          </Card>

          {/* Right: Indexed Chunks */}
          <Card className="overflow-hidden lg:col-span-6">
            <CardHeader
              title={`Indexed Chunks (${filteredChunks.length})`}
              subtitle="Legal-aware segments preserved for citation matching"
              action={
                <label className="flex cursor-pointer items-center gap-2 text-[14px] font-medium text-slate-600">
                  <input
                    type="checkbox"
                    checked={showRaw}
                    onChange={(e) => setShowRaw(e.target.checked)}
                    className="h-4 w-4 rounded border-slate-300 text-indigo-600"
                  />
                  <span>Show raw source text</span>
                </label>
              }
            />
            <CardContent className="p-4">
              <SearchInput
                value={chunkFilter}
                onChange={(e) => setChunkFilter(e.target.value)}
                onClear={() => setChunkFilter('')}
                placeholder="Search inside chunks, headings, or locators…"
                className="mb-3.5"
              />

              <div className="max-h-[590px] space-y-3 overflow-y-auto pr-1">
                {filteredChunks.map((chunk) => {
                  const textBody = showRaw && chunk.raw_text ? chunk.raw_text : chunk.text
                  return (
                    <div
                      key={chunk.chunk_id}
                      className="group rounded-2xl border border-[#e1e6ef] bg-[#f8fafd] p-4 transition hover:border-[#c2d4f8] hover:bg-white"
                    >
                      <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <Badge tone="indigo">
                            Chunk #{chunk.chunk_index + 1} • {chunk.page_locator}
                          </Badge>
                          {chunk.section_heading && (
                            <Badge tone="neutral">{chunk.section_heading}</Badge>
                          )}
                        </div>
                        <button
                          type="button"
                          onClick={() => handleCopyExcerpt(textBody)}
                          aria-label="Copy chunk text"
                          className="rounded-md p-1.5 text-slate-400 opacity-75 transition hover:bg-slate-100 hover:text-slate-700 group-hover:opacity-100"
                        >
                          <Copy className="h-4 w-4" />
                        </button>
                      </div>
                      <p className="text-[15px] leading-relaxed whitespace-pre-wrap text-slate-800">
                        {textBody}
                      </p>
                    </div>
                  )
                })}
                {filteredChunks.length === 0 && (
                  <p className="py-10 text-center text-[15px] text-slate-500">
                    No indexed chunks match your filter.
                  </p>
                )}
              </div>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  )
}
