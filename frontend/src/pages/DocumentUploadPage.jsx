import { useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  CheckCircle2,
  FileCheck2,
  FileText,
  FolderOpen,
  MessageSquareText,
  ShieldAlert,
  ShieldCheck,
  UploadCloud,
  X,
} from 'lucide-react'
import { LegalDisclaimer, StatusBanner } from '../components/StatusBanner'
import { Badge, Button, Card, CardContent, FileTypeBadge, PageHeader } from '../components/ui'
import { useToast } from '../hooks/useToast'
import { documentsApi, extractErrorMessage } from '../services/api'

const ALLOWED_EXTENSIONS = ['.pdf', '.docx', '.txt']
const MAX_FILE_SIZE_BYTES = 25 * 1024 * 1024

export function DocumentUploadPage() {
  const toast = useToast()
  const fileInputRef = useRef(null)
  const [file, setFile] = useState(null)
  const [replaceExisting, setReplaceExisting] = useState(false)
  const [dragActive, setDragActive] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [progress, setProgress] = useState(0)
  const [error, setError] = useState('')
  const [result, setResult] = useState(null)

  const validateSelectedFile = (candidate) => {
    if (!candidate) return null
    const lower = candidate.name.toLowerCase()
    if (!ALLOWED_EXTENSIONS.some((ext) => lower.endsWith(ext))) {
      setError('Unsupported file format. Only PDF, DOCX, and TXT files are accepted.')
      return null
    }
    if (candidate.size === 0) {
      setError('The selected file is empty (0 bytes).')
      return null
    }
    if (candidate.size > MAX_FILE_SIZE_BYTES) {
      setError('File exceeds the 25 MB upload limit.')
      return null
    }
    setError('')
    return candidate
  }

  const handleFileChange = (e) => {
    const picked = validateSelectedFile(e.target.files?.[0])
    setFile(picked)
    setResult(null)
  }

  const handleDrop = (e) => {
    e.preventDefault()
    setDragActive(false)
    const picked = validateSelectedFile(e.dataTransfer.files?.[0])
    setFile(picked)
    setResult(null)
  }

  const clearSelectedFile = () => {
    setFile(null)
    if (fileInputRef.current) {
      fileInputRef.current.value = ''
    }
  }

  const handleUpload = async (e) => {
    e.preventDefault()
    if (!file) {
      setError('Please choose a PDF, DOCX, or TXT document first.')
      return
    }
    setUploading(true)
    setProgress(12)
    setError('')
    setResult(null)
    try {
      const data = await documentsApi.upload(file, {
        replaceExisting,
        onUploadProgress: (evt) => {
          if (evt.total) {
            const pct = Math.min(88, Math.max(15, Math.round((evt.loaded / evt.total) * 88)))
            setProgress(pct)
          }
        },
      })
      setProgress(100)
      setResult(data)
      toast.success(`Indexed ${data.chunks_indexed} chunks for "${data.document.filename}".`, 'Upload complete')
    } catch (err) {
      const msg = extractErrorMessage(err, 'Document upload and indexing failed.')
      setError(msg)
      toast.error(msg)
    } finally {
      setUploading(false)
    }
  }

  const pickedExt = file?.name?.split('.').pop()?.toUpperCase() || ''

  return (
    <div className="space-y-6">
      <PageHeader
        title="Upload Legal Document"
        description="Files are validated, cleaned, legal-chunked, embedded, and indexed into Qdrant & BM25."
        actions={
          <Link to="/documents">
            <Button variant="secondary" size="sm" icon={FolderOpen}>
              View Library
            </Button>
          </Link>
        }
      />

      <StatusBanner type="error" message={error} onDismiss={() => setError('')} />

      <div className="grid gap-6 lg:grid-cols-12">
        <div className="lg:col-span-8">
          <Card>
            <CardContent>
              <form onSubmit={handleUpload} className="space-y-5">
                <div
                  onDragOver={(e) => {
                    e.preventDefault()
                    setDragActive(true)
                  }}
                  onDragLeave={() => setDragActive(false)}
                  onDrop={handleDrop}
                  className={`flex flex-col items-center justify-center rounded-3xl border-2 border-dashed px-6 py-12 text-center transition-all duration-150 ${
                    dragActive
                      ? 'border-[#0b57d0] bg-[#e8f0fe]/70'
                      : 'border-[#dde3ea] bg-[#f8fafd] hover:border-[#c2d4f8] hover:bg-[#f0f4f9]/70'
                  }`}
                >
                  <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-white text-[#0b57d0] shadow-2xs ring-1 ring-[#dde3ea]">
                    <UploadCloud className="h-7 w-7" />
                  </div>
                  <p className="mt-4 text-[17px] font-semibold text-[#1f1f1f]">
                    Drag and drop a contract here, or browse from your device
                  </p>
                  <p className="mt-1.5 text-[14.5px] text-[#5f6368]">
                    Maximum file size: 25 MB • Strict validation and isolated user indexing
                  </p>

                  <div className="mt-4 flex items-center gap-2.5">
                    <FileTypeBadge fileType="pdf" />
                    <FileTypeBadge fileType="docx" />
                    <FileTypeBadge fileType="txt" />
                  </div>

                  <label className="mt-5 inline-flex cursor-pointer items-center gap-2 rounded-full border border-[#dde3ea] bg-white px-5 py-2.5 text-[14.5px] font-semibold text-[#1f1f1f] shadow-2xs transition hover:border-[#c2d4f8] hover:bg-[#f0f4f9]">
                    <span>Select File</span>
                    <input
                      ref={fileInputRef}
                      type="file"
                      accept=".pdf,.docx,.txt"
                      onChange={handleFileChange}
                      className="sr-only"
                    />
                  </label>
                </div>

                {file && (
                  <div className="flex items-center justify-between gap-3 rounded-2xl border border-[#d3e3fd] bg-[#e8f0fe]/60 px-4 py-3.5">
                    <div className="flex min-w-0 items-center gap-3">
                      <FileTypeBadge fileType={pickedExt} />
                      <div className="min-w-0">
                        <p className="truncate text-[15.5px] font-semibold text-slate-900">{file.name}</p>
                        <p className="text-[13.5px] text-slate-500">
                          {(file.size / 1024).toFixed(1)} KB • Ready to ingest
                        </p>
                      </div>
                    </div>
                    {!uploading && (
                      <button
                        type="button"
                        onClick={clearSelectedFile}
                        aria-label="Remove selected file"
                        className="rounded-lg p-1.5 text-slate-400 hover:bg-white hover:text-slate-700"
                      >
                        <X className="h-4 w-4" />
                      </button>
                    )}
                  </div>
                )}

                <div className="flex flex-wrap items-center justify-between gap-4 border-t border-slate-100 pt-4">
                  <label className="flex cursor-pointer items-center gap-2.5 text-[14.5px] font-medium text-slate-700">
                    <input
                      type="checkbox"
                      checked={replaceExisting}
                      onChange={(e) => setReplaceExisting(e.target.checked)}
                      className="h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
                    />
                    <span>Replace &amp; re-index if an identical document already exists</span>
                  </label>

                  <Button
                    type="submit"
                    variant="primary"
                    size="md"
                    loading={uploading}
                    disabled={!file || uploading}
                    icon={UploadCloud}
                  >
                    {uploading ? 'Processing & Indexing…' : 'Upload & Index'}
                  </Button>
                </div>

                {uploading && (
                  <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
                    <div className="mb-2 flex items-center justify-between text-[14px] font-medium text-slate-700">
                      <span>
                        {progress < 50
                          ? 'Uploading and validating document…'
                          : progress < 90
                            ? 'Extracting text, chunking clauses, and generating embeddings…'
                            : 'Finalizing Qdrant & BM25 indexes…'}
                      </span>
                      <span className="font-semibold tabular-nums">{progress}%</span>
                    </div>
                    <div className="h-2 w-full overflow-hidden rounded-full bg-slate-200">
                      <div
                        className="h-full rounded-full bg-[#0b57d0] transition-all duration-300"
                        style={{ width: `${progress}%` }}
                      />
                    </div>
                  </div>
                )}
              </form>
            </CardContent>
          </Card>
        </div>

        {/* Right info column */}
        <div className="space-y-4 lg:col-span-4">
          <Card>
            <CardContent className="space-y-4">
              <div className="flex items-center gap-2.5">
                <ShieldCheck className="h-5 w-5 text-emerald-600" />
                <h2 className="text-[18px] font-semibold text-slate-900">Ingestion Pipeline</h2>
              </div>
              <ol className="space-y-3 text-[14.5px] text-slate-600">
                <li className="flex items-start gap-2.5">
                  <Badge tone="neutral">1</Badge>
                  <span>Extension, size, and file-integrity validation</span>
                </li>
                <li className="flex items-start gap-2.5">
                  <Badge tone="neutral">2</Badge>
                  <span>PyMuPDF / python-docx / UTF-8 text extraction</span>
                </li>
                <li className="flex items-start gap-2.5">
                  <Badge tone="neutral">3</Badge>
                  <span>Legal clause boundary chunking preserving page locators</span>
                </li>
                <li className="flex items-start gap-2.5">
                  <Badge tone="neutral">4</Badge>
                  <span>Sentence-Transformer vectors stored in per-user Qdrant + BM25</span>
                </li>
              </ol>
            </CardContent>
          </Card>
        </div>
      </div>

      {result && (
        <div className="rounded-2xl border border-emerald-200 bg-emerald-50/70 p-6 shadow-xs animate-fade-slide-up">
          <div className="flex items-start gap-3.5">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-emerald-100 text-emerald-700">
              <CheckCircle2 className="h-5 w-5" />
            </div>
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2.5">
                <h2 className="text-[19px] font-semibold text-emerald-950">{result.message}</h2>
                <Badge tone="emerald" dot>
                  {result.indexing_status}
                </Badge>
              </div>
              <p className="mt-2 text-[14.5px] text-emerald-900">
                Document ID: <code className="rounded bg-white/80 px-1.5 py-0.5 font-mono text-[13.5px]">{result.document.document_id}</code>{' '}
                • Chunks Indexed: <strong>{result.chunks_indexed}</strong>
                {result.job_id && (
                  <>
                    {' '}
                    • Job ID: <code className="rounded bg-white/80 px-1.5 py-0.5 font-mono text-[13.5px]">{result.job_id}</code>
                  </>
                )}
              </p>
              <div className="mt-4 flex flex-wrap gap-2.5">
                <Link to={`/documents/${result.document.document_id}`}>
                  <Button variant="secondary" size="sm" icon={FileText}>
                    Open Document Viewer
                  </Button>
                </Link>
                <Link to={`/chat?doc=${result.document.document_id}`}>
                  <Button variant="primary" size="sm" icon={MessageSquareText}>
                    Ask AI Questions
                  </Button>
                </Link>
                <Link to={`/analysis/clauses?doc=${result.document.document_id}`}>
                  <Button variant="secondary" size="sm" icon={FileCheck2}>
                    Extract Clauses
                  </Button>
                </Link>
                <Link to={`/analysis/risks?doc=${result.document.document_id}`}>
                  <Button variant="secondary" size="sm" icon={ShieldAlert}>
                    Run Risk Screening
                  </Button>
                </Link>
              </div>
            </div>
          </div>
        </div>
      )}

      <LegalDisclaimer />
    </div>
  )
}
