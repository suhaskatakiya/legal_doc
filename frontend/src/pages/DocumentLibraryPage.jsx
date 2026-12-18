import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Download,
  Eye,
  FileCheck2,
  FileText,
  LayoutGrid,
  List,
  MessageSquareText,
  RefreshCw,
  ShieldAlert,
  Trash2,
  UploadCloud,
} from 'lucide-react'
import { StatusBanner } from '../components/StatusBanner'
import {
  Badge,
  Button,
  Card,
  CardContent,
  ConfirmDialog,
  EmptyState,
  FileTypeBadge,
  PageHeader,
  SearchInput,
  StatusBadge,
  TableSkeleton,
  Tabs,
} from '../components/ui'
import { useToast } from '../hooks/useToast'
import { documentsApi, extractErrorMessage, triggerBlobDownload } from '../services/api'

export function DocumentLibraryPage() {
  const toast = useToast()
  const [documents, setDocuments] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [search, setSearch] = useState('')
  const [typeFilter, setTypeFilter] = useState('all')
  const [viewMode, setViewMode] = useState('table')
  const [confirmDoc, setConfirmDoc] = useState(null)
  const [deleting, setDeleting] = useState(false)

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

  const handleConfirmDelete = async () => {
    if (!confirmDoc) return
    setDeleting(true)
    setError('')
    try {
      await documentsApi.delete(confirmDoc.document_id)
      setDocuments((prev) => prev.filter((item) => item.document_id !== confirmDoc.document_id))
      toast.success(`Removed "${confirmDoc.filename}" and all associated vector indexes.`)
      setConfirmDoc(null)
    } catch (err) {
      const msg = extractErrorMessage(err, 'Failed to delete document.')
      setError(msg)
      toast.error(msg)
    } finally {
      setDeleting(false)
    }
  }

  const handleDownload = async (doc) => {
    try {
      const blob = await documentsApi.fetchFileBlob(doc.document_id, { download: true })
      triggerBlobDownload(blob, doc.filename)
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Unable to download document file.'))
    }
  }

  const counts = {
    all: documents.length,
    pdf: documents.filter((d) => d.file_type === 'pdf').length,
    docx: documents.filter((d) => d.file_type === 'docx').length,
    txt: documents.filter((d) => d.file_type === 'txt').length,
  }

  const filtered = documents.filter((doc) => {
    const q = search.trim().toLowerCase()
    const matchesSearch =
      !q || doc.filename.toLowerCase().includes(q) || doc.document_id.toLowerCase().includes(q)
    const matchesType = typeFilter === 'all' || doc.file_type === typeFilter
    return matchesSearch && matchesType
  })

  return (
    <div className="space-y-6">
      <PageHeader
        title="Document Library"
        description="Inspect, query, analyze, download, or manage your uploaded contracts."
        badge={<Badge tone="indigo">{documents.length} total</Badge>}
        actions={
          <>
            <Button
              variant="secondary"
              size="sm"
              icon={RefreshCw}
              loading={loading}
              onClick={loadDocuments}
            >
              Refresh
            </Button>
            <Link to="/upload">
              <Button variant="primary" size="sm" icon={UploadCloud}>
                Upload Document
              </Button>
            </Link>
          </>
        }
      />

      <StatusBanner type="error" message={error} onDismiss={() => setError('')} />

      {/* Filter Toolbar */}
      <Card>
        <CardContent className="flex flex-wrap items-center justify-between gap-3 py-3.5">
          <div className="flex min-w-0 flex-1 flex-wrap items-center gap-3">
            <SearchInput
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              onClear={() => setSearch('')}
              placeholder="Search filename or document ID…"
              className="min-w-[220px] flex-1 sm:max-w-sm"
            />
            <Tabs
              activeTab={typeFilter}
              onChange={setTypeFilter}
              tabs={[
                { id: 'all', label: 'All', count: counts.all },
                { id: 'pdf', label: 'PDF', count: counts.pdf },
                { id: 'docx', label: 'DOCX', count: counts.docx },
                { id: 'txt', label: 'TXT', count: counts.txt },
              ]}
            />
          </div>

          <div className="flex items-center gap-1 rounded-full border border-[#e1e6ef] bg-[#f0f4f9] p-1">
            <button
              type="button"
              onClick={() => setViewMode('table')}
              aria-label="Table view"
              className={`rounded-full p-2 transition ${
                viewMode === 'table'
                  ? 'bg-white text-[#0b57d0] shadow-2xs'
                  : 'text-[#5f6368] hover:text-[#1f1f1f]'
              }`}
            >
              <List className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={() => setViewMode('cards')}
              aria-label="Card view"
              className={`rounded-full p-2 transition ${
                viewMode === 'cards'
                  ? 'bg-white text-[#0b57d0] shadow-2xs'
                  : 'text-[#5f6368] hover:text-[#1f1f1f]'
              }`}
            >
              <LayoutGrid className="h-4 w-4" />
            </button>
          </div>
        </CardContent>
      </Card>

      {loading ? (
        <TableSkeleton rows={5} columns={5} />
      ) : filtered.length === 0 ? (
        <EmptyState
          icon={FileText}
          title={documents.length === 0 ? 'No documents uploaded yet.' : 'No documents match your filter.'}
          description={
            documents.length === 0
              ? 'Upload your first PDF, DOCX, or TXT contract to unlock AI Q&A, clause extraction, and risk screening.'
              : 'Adjust your search query or selected document format tab.'
          }
          action={
            documents.length === 0 && (
              <Link to="/upload">
                <Button variant="primary" size="sm" icon={UploadCloud}>
                  Upload Your First Contract
                </Button>
              </Link>
            )
          }
        />
      ) : viewMode === 'cards' ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {filtered.map((doc) => (
            <Card key={doc.document_id} hover className="flex flex-col justify-between p-5">
              <div>
                <div className="flex items-start justify-between gap-2">
                  <FileTypeBadge fileType={doc.file_type} />
                  <StatusBadge status={doc.indexing_status || 'indexed'} />
                </div>
                <Link
                  to={`/documents/${doc.document_id}`}
                  className="mt-3 block truncate text-[17px] font-semibold text-slate-900 hover:text-indigo-600"
                >
                  {doc.filename}
                </Link>
                <p className="mt-1 font-mono text-[13px] text-slate-500">{doc.document_id}</p>
                <div className="mt-3 flex flex-wrap gap-2 text-[14px] text-slate-600">
                  <span>{doc.total_chunks} chunks</span>
                  <span>•</span>
                  <span>
                    {doc.has_reliable_pagination ? `${doc.total_pages} pages` : 'Paragraph locators'}
                  </span>
                  <span>•</span>
                  <span>{(doc.file_size_bytes / 1024).toFixed(1)} KB</span>
                </div>
              </div>

              <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3.5">
                <Link
                  to={`/documents/${doc.document_id}`}
                  className="inline-flex items-center gap-1.5 rounded-full border border-[#dde3ea] px-3.5 py-1.5 text-[13.5px] font-medium text-[#444746] hover:bg-[#f0f4f9]"
                >
                  <Eye className="h-4 w-4" />
                  <span>View</span>
                </Link>
                <Link
                  to={`/chat?doc=${doc.document_id}`}
                  className="inline-flex items-center gap-1.5 rounded-full bg-[#e8f0fe] px-3.5 py-1.5 text-[13.5px] font-semibold text-[#0b57d0] hover:bg-[#d3e3fd]"
                >
                  <MessageSquareText className="h-4 w-4" />
                  <span>Chat</span>
                </Link>
                <button
                  type="button"
                  onClick={() => handleDownload(doc)}
                  className="inline-flex items-center gap-1 rounded-full border border-[#dde3ea] px-2.5 py-1.5 text-[13.5px] font-medium text-[#444746] hover:bg-[#f0f4f9]"
                  aria-label={`Download ${doc.filename}`}
                >
                  <Download className="h-4 w-4" />
                </button>
                <button
                  type="button"
                  onClick={() => setConfirmDoc(doc)}
                  className="ml-auto inline-flex items-center gap-1.5 rounded-full bg-rose-50 px-3.5 py-1.5 text-[13.5px] font-medium text-rose-700 hover:bg-rose-100"
                >
                  <Trash2 className="h-4 w-4" />
                  <span>Delete</span>
                </button>
              </div>
            </Card>
          ))}
        </div>
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-[15px]">
              <thead className="bg-slate-50/80 text-[13px] font-semibold tracking-wider text-slate-500 uppercase">
                <tr>
                  <th className="px-5 py-3.5">Document</th>
                  <th className="px-4 py-3.5">Format &amp; Status</th>
                  <th className="px-4 py-3.5">Coverage</th>
                  <th className="px-4 py-3.5">Uploaded</th>
                  <th className="px-5 py-3.5 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filtered.map((doc) => (
                  <tr key={doc.document_id} className="transition-colors hover:bg-slate-50/70">
                    <td className="px-5 py-4">
                      <Link
                        to={`/documents/${doc.document_id}`}
                        className="text-[15.5px] font-semibold text-slate-900 hover:text-indigo-600"
                      >
                        {doc.filename}
                      </Link>
                      <p className="mt-1 text-[13px] text-slate-500">
                        <code className="font-mono text-[13px]">{doc.document_id}</code> •{' '}
                        {(doc.file_size_bytes / 1024).toFixed(1)} KB
                      </p>
                    </td>
                    <td className="px-4 py-4">
                      <div className="flex flex-wrap items-center gap-2">
                        <FileTypeBadge fileType={doc.file_type} />
                        <StatusBadge status={doc.indexing_status || 'indexed'} />
                      </div>
                    </td>
                    <td className="px-4 py-4 text-[14px] text-slate-600">
                      <p className="font-medium text-slate-800">{doc.total_chunks} chunks</p>
                      <p className="text-slate-500">
                        {doc.has_reliable_pagination
                          ? `${doc.total_pages} pages`
                          : 'Paragraph locators'}
                      </p>
                    </td>
                    <td className="px-4 py-4 text-[14px] text-slate-500">
                      {new Date(doc.created_at).toLocaleString()}
                    </td>
                    <td className="px-5 py-4">
                      <div className="flex flex-wrap justify-end gap-2">
                        <Link
                          to={`/documents/${doc.document_id}`}
                          className="inline-flex items-center gap-1.5 rounded-full border border-[#dde3ea] bg-white px-3.5 py-1.5 text-[13.5px] font-medium text-[#444746] hover:bg-[#f0f4f9]"
                        >
                          <Eye className="h-4 w-4" />
                          <span>View</span>
                        </Link>
                        <Link
                          to={`/chat?doc=${doc.document_id}`}
                          className="inline-flex items-center gap-1.5 rounded-full bg-[#e8f0fe] px-3.5 py-1.5 text-[13.5px] font-semibold text-[#0b57d0] hover:bg-[#d3e3fd]"
                        >
                          <MessageSquareText className="h-4 w-4" />
                          <span>Chat</span>
                        </Link>
                        <Link
                          to={`/analysis/clauses?doc=${doc.document_id}`}
                          className="inline-flex items-center gap-1.5 rounded-full bg-sky-50 px-3.5 py-1.5 text-[13.5px] font-medium text-sky-700 hover:bg-sky-100"
                        >
                          <FileCheck2 className="h-4 w-4" />
                          <span>Clauses</span>
                        </Link>
                        <Link
                          to={`/analysis/risks?doc=${doc.document_id}`}
                          className="inline-flex items-center gap-1.5 rounded-full bg-amber-50 px-3.5 py-1.5 text-[13.5px] font-medium text-amber-800 hover:bg-amber-100"
                        >
                          <ShieldAlert className="h-4 w-4" />
                          <span>Risks</span>
                        </Link>
                        <button
                          type="button"
                          onClick={() => handleDownload(doc)}
                          aria-label={`Download ${doc.filename}`}
                          className="inline-flex items-center gap-1 rounded-full border border-[#dde3ea] bg-white px-2.5 py-1.5 text-[13.5px] font-medium text-[#444746] hover:bg-[#f0f4f9]"
                        >
                          <Download className="h-4 w-4" />
                        </button>
                        <button
                          type="button"
                          onClick={() => setConfirmDoc(doc)}
                          className="inline-flex items-center gap-1.5 rounded-full bg-rose-50 px-3.5 py-1.5 text-[13.5px] font-medium text-rose-700 hover:bg-rose-100"
                        >
                          <Trash2 className="h-4 w-4" />
                          <span>Delete</span>
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      <ConfirmDialog
        open={Boolean(confirmDoc)}
        onClose={() => setConfirmDoc(null)}
        onConfirm={handleConfirmDelete}
        loading={deleting}
        title="Delete document permanently?"
        confirmLabel="Delete Document"
        message={
          confirmDoc
            ? `Delete "${confirmDoc.filename}"? This removes its indexed Qdrant vectors, BM25 entries, stored analyses, contract comparisons, and associated PDF reports.`
            : ''
        }
      />
    </div>
  )
}
