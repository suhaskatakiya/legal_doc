import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Eye,
  FileCheck2,
  FileText,
  MessageSquareText,
  RefreshCw,
  Search,
  ShieldAlert,
  Trash2,
  UploadCloud,
} from 'lucide-react'
import { StatusBanner } from '../components/StatusBanner'
import { documentsApi, extractErrorMessage } from '../services/api'

export function DocumentLibraryPage() {
  const [documents, setDocuments] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [search, setSearch] = useState('')
  const [typeFilter, setTypeFilter] = useState('all')
  const [deletingId, setDeletingId] = useState(null)

  const loadDocuments = async () => {
    setLoading(true)
    setError('')
    try {
      const res = await documentsApi.list()
      setDocuments(res.documents || [])
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load documents.'))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    let active = true
    documentsApi
      .list()
      .then((res) => {
        if (active) setDocuments(res.documents || [])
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
  }, [])

  const handleDelete = async (doc) => {
    if (
      !window.confirm(
        `Delete "${doc.filename}"? This removes its indexed chunks, stored analyses, comparisons, and generated PDF reports.`,
      )
    ) {
      return
    }
    setDeletingId(doc.document_id)
    setError('')
    setSuccess('')
    try {
      await documentsApi.delete(doc.document_id)
      setDocuments((prev) => prev.filter((item) => item.document_id !== doc.document_id))
      setSuccess(`Deleted "${doc.filename}" and all associated search indexes.`)
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to delete document.'))
    } finally {
      setDeletingId(null)
    }
  }

  const filtered = documents.filter((doc) => {
    const matchesSearch =
      !search.trim() ||
      doc.filename.toLowerCase().includes(search.trim().toLowerCase()) ||
      doc.document_id.toLowerCase().includes(search.trim().toLowerCase())
    const matchesType = typeFilter === 'all' || doc.file_type === typeFilter
    return matchesSearch && matchesType
  })

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Document Library</h1>
          <p className="mt-1 text-sm text-slate-600">
            Inspect, chat with, analyze, or delete your uploaded legal agreements.
          </p>
        </div>
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={loadDocuments}
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>Refresh</span>
          </button>
          <Link
            to="/upload"
            className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
          >
            <UploadCloud className="h-4 w-4" />
            <span>Upload Document</span>
          </Link>
        </div>
      </div>

      <StatusBanner type="error" message={error} onDismiss={() => setError('')} />
      <StatusBanner type="success" message={success} onDismiss={() => setSuccess('')} />

      <div className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-200 bg-white p-4">
        <div className="relative min-w-[240px] flex-1">
          <Search className="absolute top-2.5 left-3 h-4 w-4 text-slate-400" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filter by filename or document ID…"
            className="w-full rounded-lg border border-slate-300 py-2 pr-3 pl-9 text-sm focus:border-indigo-500 focus:outline-none"
          />
        </div>
        <select
          value={typeFilter}
          onChange={(e) => setTypeFilter(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-700 focus:border-indigo-500 focus:outline-none"
        >
          <option value="all">All Formats</option>
          <option value="pdf">PDF</option>
          <option value="docx">DOCX</option>
          <option value="txt">TXT</option>
        </select>
      </div>

      {loading ? (
        <div className="rounded-xl border border-slate-200 bg-white p-10 text-center text-sm text-slate-500">
          Loading document library…
        </div>
      ) : filtered.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-10 text-center">
          <FileText className="mx-auto h-8 w-8 text-slate-400" />
          <p className="mt-3 text-sm font-medium text-slate-700">
            {documents.length === 0
              ? 'No documents uploaded yet.'
              : 'No documents match your filter.'}
          </p>
          {documents.length === 0 && (
            <Link
              to="/upload"
              className="mt-3 inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
            >
              Upload Your First Contract
            </Link>
          )}
        </div>
      ) : (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xs">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
              <thead className="bg-slate-50 text-xs font-semibold tracking-wide text-slate-600 uppercase">
                <tr>
                  <th className="px-4 py-3">Document</th>
                  <th className="px-4 py-3">Format</th>
                  <th className="px-4 py-3">Coverage</th>
                  <th className="px-4 py-3">Uploaded</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filtered.map((doc) => (
                  <tr key={doc.document_id} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3.5">
                      <Link
                        to={`/documents/${doc.document_id}`}
                        className="font-semibold text-slate-900 hover:text-indigo-600"
                      >
                        {doc.filename}
                      </Link>
                      <p className="text-xs text-slate-500">
                        <code>{doc.document_id}</code> • {(doc.file_size_bytes / 1024).toFixed(1)} KB
                      </p>
                    </td>
                    <td className="px-4 py-3.5">
                      <span className="rounded bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-700 uppercase">
                        {doc.file_type}
                      </span>
                    </td>
                    <td className="px-4 py-3.5 text-xs text-slate-600">
                      <p>{doc.total_chunks} chunks</p>
                      <p className="text-slate-500">
                        {doc.has_reliable_pagination
                          ? `${doc.total_pages} pages`
                          : 'Paragraph locators'}
                      </p>
                    </td>
                    <td className="px-4 py-3.5 text-xs text-slate-500">
                      {new Date(doc.created_at).toLocaleString()}
                    </td>
                    <td className="px-4 py-3.5">
                      <div className="flex flex-wrap justify-end gap-1.5">
                        <Link
                          to={`/documents/${doc.document_id}`}
                          className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                        >
                          <Eye className="h-3.5 w-3.5" />
                          <span>View</span>
                        </Link>
                        <Link
                          to={`/chat?doc=${doc.document_id}`}
                          className="inline-flex items-center gap-1 rounded-md bg-indigo-50 px-2.5 py-1 text-xs font-medium text-indigo-700 hover:bg-indigo-100"
                        >
                          <MessageSquareText className="h-3.5 w-3.5" />
                          <span>Chat</span>
                        </Link>
                        <Link
                          to={`/analysis/clauses?doc=${doc.document_id}`}
                          className="inline-flex items-center gap-1 rounded-md bg-sky-50 px-2.5 py-1 text-xs font-medium text-sky-700 hover:bg-sky-100"
                        >
                          <FileCheck2 className="h-3.5 w-3.5" />
                          <span>Clauses</span>
                        </Link>
                        <Link
                          to={`/analysis/risks?doc=${doc.document_id}`}
                          className="inline-flex items-center gap-1 rounded-md bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-800 hover:bg-amber-100"
                        >
                          <ShieldAlert className="h-3.5 w-3.5" />
                          <span>Risks</span>
                        </Link>
                        <button
                          type="button"
                          disabled={deletingId === doc.document_id}
                          onClick={() => handleDelete(doc)}
                          className="inline-flex items-center gap-1 rounded-md bg-rose-50 px-2.5 py-1 text-xs font-medium text-rose-700 hover:bg-rose-100 disabled:opacity-50"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                          <span>Delete</span>
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}
