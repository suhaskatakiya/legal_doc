import { useState } from 'react'
import { Link } from 'react-router-dom'
import { CheckCircle2, FileText, UploadCloud } from 'lucide-react'
import { LegalDisclaimer, StatusBanner } from '../components/StatusBanner'
import { documentsApi, extractErrorMessage } from '../services/api'

const ALLOWED_EXTENSIONS = ['.pdf', '.docx', '.txt']

export function DocumentUploadPage() {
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

  const handleUpload = async (e) => {
    e.preventDefault()
    if (!file) {
      setError('Please choose a PDF, DOCX, or TXT document first.')
      return
    }
    setUploading(true)
    setProgress(5)
    setError('')
    setResult(null)
    try {
      const data = await documentsApi.upload(file, {
        replaceExisting,
        onUploadProgress: (evt) => {
          if (evt.total) {
            const pct = Math.min(90, Math.round((evt.loaded / evt.total) * 90))
            setProgress(pct)
          }
        },
      })
      setProgress(100)
      setResult(data)
    } catch (err) {
      setError(extractErrorMessage(err, 'Document upload and indexing failed.'))
    } finally {
      setUploading(false)
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">Upload Legal Document</h1>
        <p className="mt-1 text-sm text-slate-600">
          Files are validated, extracted, legal-chunked, embedded, and indexed into Qdrant & BM25.
        </p>
      </div>

      <StatusBanner type="error" message={error} onDismiss={() => setError('')} />

      <form
        onSubmit={handleUpload}
        className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs"
      >
        <div
          onDragOver={(e) => {
            e.preventDefault()
            setDragActive(true)
          }}
          onDragLeave={() => setDragActive(false)}
          onDrop={handleDrop}
          className={`flex flex-col items-center justify-center rounded-xl border-2 border-dashed p-10 text-center transition ${
            dragActive
              ? 'border-indigo-500 bg-indigo-50/70'
              : 'border-slate-300 bg-slate-50/50 hover:border-indigo-300'
          }`}
        >
          <UploadCloud className="h-10 w-10 text-indigo-600" />
          <p className="mt-3 text-sm font-semibold text-slate-900">
            Drag and drop a contract here, or browse from your computer
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Supported formats: PDF, DOCX, TXT (up to 25 MB)
          </p>
          <label className="mt-4 cursor-pointer rounded-lg border border-slate-300 bg-white px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50">
            <span>Select File</span>
            <input
              type="file"
              accept=".pdf,.docx,.txt"
              onChange={handleFileChange}
              className="hidden"
            />
          </label>
          {file && (
            <div className="mt-4 inline-flex items-center gap-2 rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-1.5 text-xs font-medium text-indigo-800">
              <FileText className="h-3.5 w-3.5" />
              <span>
                {file.name} ({(file.size / 1024).toFixed(1)} KB)
              </span>
            </div>
          )}
        </div>

        <div className="mt-5 flex flex-wrap items-center justify-between gap-4">
          <label className="flex items-center gap-2 text-xs font-medium text-slate-700">
            <input
              type="checkbox"
              checked={replaceExisting}
              onChange={(e) => setReplaceExisting(e.target.checked)}
              className="h-4 w-4 rounded border-slate-300 text-indigo-600"
            />
            <span>Replace & re-index if an identical document was already uploaded</span>
          </label>

          <button
            type="submit"
            disabled={!file || uploading}
            className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60"
          >
            <UploadCloud className="h-4 w-4" />
            <span>{uploading ? 'Processing & Indexing…' : 'Upload & Index'}</span>
          </button>
        </div>

        {uploading && (
          <div className="mt-5">
            <div className="mb-1 flex justify-between text-xs text-slate-600">
              <span>Uploading, extracting text, generating embeddings, and indexing…</span>
              <span>{progress}%</span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-slate-200">
              <div
                className="h-full bg-indigo-600 transition-all duration-300"
                style={{ width: `${progress}%` }}
              />
            </div>
          </div>
        )}
      </form>

      {result && (
        <div className="rounded-2xl border border-emerald-200 bg-emerald-50/70 p-6">
          <div className="flex items-start gap-3">
            <CheckCircle2 className="mt-0.5 h-5 w-5 text-emerald-600" />
            <div className="flex-1">
              <h2 className="text-base font-semibold text-emerald-950">{result.message}</h2>
              <p className="mt-1 text-xs text-emerald-800">
                Document ID: <code>{result.document.document_id}</code> • Chunks Indexed:{' '}
                <strong>{result.chunks_indexed}</strong> • Status:{' '}
                <strong>{result.indexing_status}</strong>
                {result.job_id && (
                  <>
                    {' '}
                    • Job ID: <code>{result.job_id}</code>
                  </>
                )}
              </p>
              <div className="mt-4 flex flex-wrap gap-2.5">
                <Link
                  to={`/documents/${result.document.document_id}`}
                  className="rounded-lg bg-white px-3.5 py-2 text-xs font-semibold text-slate-800 shadow-xs hover:bg-slate-50"
                >
                  Open Document Viewer
                </Link>
                <Link
                  to={`/chat?doc=${result.document.document_id}`}
                  className="rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
                >
                  Ask AI Questions
                </Link>
                <Link
                  to={`/analysis/clauses?doc=${result.document.document_id}`}
                  className="rounded-lg border border-emerald-300 bg-white px-3.5 py-2 text-xs font-semibold text-emerald-900 hover:bg-emerald-50"
                >
                  Extract Clauses
                </Link>
                <Link
                  to={`/analysis/risks?doc=${result.document.document_id}`}
                  className="rounded-lg border border-emerald-300 bg-white px-3.5 py-2 text-xs font-semibold text-emerald-900 hover:bg-emerald-50"
                >
                  Run Risk Screening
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
