import { useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import {
  AlertCircle,
  BookOpen,
  ChevronDown,
  ChevronUp,
  Edit3,
  ExternalLink,
  FileText,
  Loader2,
  MessageSquarePlus,
  PanelLeft,
  Scale,
  Send,
  Sparkles,
  Trash2,
} from 'lucide-react'
import { LegalDisclaimer, StatusBanner } from '../components/StatusBanner'
import {
  Badge,
  Button,
  Card,
  ConfirmDialog,
  MarkdownContent,
  PageHeader,
  PromptDialog,
  Skeleton,
} from '../components/ui'
import { useToast } from '../hooks/useToast'
import { chatApi, documentsApi, extractErrorMessage } from '../services/api'

const SUGGESTED_PROMPTS = [
  'What is the termination notice period and any termination for cause terms?',
  'Summarize all payment deadlines, fees, and late interest provisions.',
  'Are there liability caps, indemnification duties, or confidentiality survival periods?',
]

export function ChatPage() {
  const toast = useToast()
  const [searchParams] = useSearchParams()
  const initialDoc = searchParams.get('doc')
  const messagesContainerRef = useRef(null)

  const [documents, setDocuments] = useState([])
  const [selectedDocIds, setSelectedDocIds] = useState(initialDoc ? [initialDoc] : [])
  const [conversations, setConversations] = useState([])
  const [activeConv, setActiveConv] = useState(null)
  const [question, setQuestion] = useState('')
  const [sending, setSending] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [expandedEvidenceMsgId, setExpandedEvidenceMsgId] = useState(null)
  const [showMobileRail, setShowMobileRail] = useState(false)

  const [renameTarget, setRenameTarget] = useState(null)
  const [renaming, setRenaming] = useState(false)
  const [deleteTargetId, setDeleteTargetId] = useState(null)
  const [deletingConv, setDeletingConv] = useState(false)

  useEffect(() => {
    let active = true
    Promise.all([documentsApi.list(), chatApi.listConversations()])
      .then(async ([docsRes, convsRes]) => {
        if (!active) return
        setDocuments(docsRes.documents || [])
        const convList = convsRes.conversations || []
        setConversations(convList)
        if (convList.length > 0) {
          const detail = await chatApi.getConversation(convList[0].conversation_id)
          if (!active) return
          setActiveConv(detail)
          if (!initialDoc && Array.isArray(detail.document_ids) && detail.document_ids.length > 0) {
            setSelectedDocIds(detail.document_ids)
          }
        }
      })
      .catch((err) => {
        if (active) setError(extractErrorMessage(err, 'Failed to load chat workspace.'))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [initialDoc])

  useEffect(() => {
    const el = messagesContainerRef.current
    if (el && (activeConv?.messages?.length > 0 || sending)) {
      el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' })
    }
  }, [activeConv?.messages?.length, sending])

  const selectConversation = async (convId) => {
    setError('')
    setShowMobileRail(false)
    try {
      const detail = await chatApi.getConversation(convId)
      setActiveConv(detail)
      if (detail.document_ids?.length > 0) {
        setSelectedDocIds(detail.document_ids)
      }
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load conversation history.'))
    }
  }

  const handleNewConversation = async () => {
    setError('')
    setShowMobileRail(false)
    try {
      const created = await chatApi.createConversation({
        documentIds: selectedDocIds.length > 0 ? selectedDocIds : null,
      })
      setActiveConv(created)
      setConversations((prev) => [
        {
          conversation_id: created.conversation_id,
          title: created.title,
          document_ids: created.document_ids,
          message_count: 0,
          created_at: created.created_at,
          updated_at: created.updated_at,
        },
        ...prev,
      ])
    } catch (err) {
      setError(extractErrorMessage(err, 'Unable to start a new conversation.'))
    }
  }

  const handleRenameSubmit = async (nextTitle) => {
    if (!renameTarget) return
    setRenaming(true)
    try {
      const updated = await chatApi.renameConversation(renameTarget.conversation_id, nextTitle)
      setConversations((prev) =>
        prev.map((c) =>
          c.conversation_id === updated.conversation_id ? { ...c, title: updated.title } : c,
        ),
      )
      if (activeConv?.conversation_id === updated.conversation_id) {
        setActiveConv(updated)
      }
      setRenameTarget(null)
      toast.success('Conversation renamed.')
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to rename conversation.'))
    } finally {
      setRenaming(false)
    }
  }

  const handleConfirmDeleteConversation = async () => {
    if (!deleteTargetId) return
    setDeletingConv(true)
    try {
      await chatApi.deleteConversation(deleteTargetId)
      const remaining = conversations.filter((c) => c.conversation_id !== deleteTargetId)
      setConversations(remaining)
      if (activeConv?.conversation_id === deleteTargetId) {
        if (remaining.length > 0) {
          await selectConversation(remaining[0].conversation_id)
        } else {
          setActiveConv(null)
        }
      }
      setDeleteTargetId(null)
      toast.success('Conversation deleted.')
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to delete conversation.'))
    } finally {
      setDeletingConv(false)
    }
  }

  const toggleDocSelection = (docId) => {
    setSelectedDocIds((prev) =>
      prev.includes(docId) ? prev.filter((id) => id !== docId) : [...prev, docId],
    )
  }

  const submitQuestion = async (rawText) => {
    const cleanQ = rawText.trim()
    if (!cleanQ || sending) return
    if (documents.length === 0) {
      setError('Upload at least one legal document before asking questions.')
      return
    }
    setSending(true)
    setError('')

    try {
      let targetConvId = activeConv?.conversation_id || null
      if (!targetConvId) {
        const created = await chatApi.createConversation({
          documentIds: selectedDocIds.length > 0 ? selectedDocIds : null,
        })
        targetConvId = created.conversation_id
        setActiveConv(created)
      }

      await chatApi.ask({
        question: cleanQ,
        conversationId: targetConvId,
        documentIds: selectedDocIds.length > 0 ? selectedDocIds : null,
      })
      setQuestion('')
      const refreshedDetail = await chatApi.getConversation(targetConvId)
      setActiveConv(refreshedDetail)
      const listRes = await chatApi.listConversations()
      setConversations(listRes.conversations || [])
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to generate grounded answer.'))
    } finally {
      setSending(false)
    }
  }

  const handleSend = (e) => {
    e.preventDefault()
    submitQuestion(question)
  }

  const scopedDocsLabel =
    selectedDocIds.length === 0
      ? `All indexed documents (${documents.length})`
      : `${selectedDocIds.length} document${selectedDocIds.length > 1 ? 's' : ''} scoped`

  return (
    <div className="space-y-4">
      <PageHeader
        title="AI Document Chat"
        description="Ask multi-turn legal review questions grounded strictly in retrieved document evidence."
        actions={
          <>
            <Button
              variant="secondary"
              size="sm"
              icon={PanelLeft}
              onClick={() => setShowMobileRail((v) => !v)}
              className="lg:hidden"
            >
              History &amp; Scope
            </Button>
            <Button
              variant="primary"
              size="sm"
              icon={MessageSquarePlus}
              onClick={handleNewConversation}
            >
              New Conversation
            </Button>
          </>
        }
      />

      <StatusBanner type="error" message={error} onDismiss={() => setError('')} />

      <div className="grid gap-5 lg:grid-cols-12">
        {/* Left sidebar: Document Scope + Conversation History */}
        <div
          className={`space-y-4 lg:col-span-4 lg:block ${showMobileRail ? 'block' : 'hidden'}`}
        >
          <Card className="p-4">
            <div className="mb-2.5 flex items-center justify-between gap-2">
              <h2 className="text-xs font-semibold tracking-wider text-slate-600 uppercase">
                Document Scope ({selectedDocIds.length || 'All'})
              </h2>
              {selectedDocIds.length > 0 && (
                <button
                  type="button"
                  onClick={() => setSelectedDocIds([])}
                  className="text-[11px] font-semibold text-indigo-600 hover:underline"
                >
                  Use All
                </button>
              )}
            </div>
            {documents.length === 0 ? (
              <p className="text-xs text-slate-500">
                No documents uploaded yet.{' '}
                <Link to="/upload" className="font-semibold text-indigo-600 hover:underline">
                  Upload one
                </Link>
              </p>
            ) : (
              <div className="max-h-44 space-y-1 overflow-y-auto pr-1">
                {documents.map((doc) => {
                  const checked = selectedDocIds.includes(doc.document_id)
                  return (
                    <label
                      key={doc.document_id}
                      className={`flex cursor-pointer items-center gap-2.5 rounded-lg border px-2.5 py-1.5 text-xs transition ${
                        checked
                          ? 'border-indigo-200 bg-indigo-50/70 text-indigo-950'
                          : 'border-transparent hover:bg-slate-50'
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => toggleDocSelection(doc.document_id)}
                        className="rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
                      />
                      <FileText className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                      <span className="truncate font-medium">{doc.filename}</span>
                    </label>
                  )
                })}
              </div>
            )}
          </Card>

          <Card className="p-4">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-xs font-semibold tracking-wider text-slate-600 uppercase">
                Conversations ({conversations.length})
              </h2>
            </div>

            {loading ? (
              <div className="space-y-2">
                <Skeleton className="h-11 w-full" />
                <Skeleton className="h-11 w-full" />
                <Skeleton className="h-11 w-full" />
              </div>
            ) : conversations.length === 0 ? (
              <p className="rounded-lg border border-dashed border-slate-200 p-4 text-center text-xs text-slate-500">
                No conversations yet. Ask a question to start a cited thread.
              </p>
            ) : (
              <ul className="max-h-[380px] space-y-1.5 overflow-y-auto pr-1">
                {conversations.map((conv) => {
                  const isActive = activeConv?.conversation_id === conv.conversation_id
                  return (
                    <li
                      key={conv.conversation_id}
                      className={`group flex items-center justify-between gap-2 rounded-xl border px-3 py-2 text-xs transition ${
                        isActive
                          ? 'border-indigo-200 bg-indigo-50/80 text-indigo-950'
                          : 'border-transparent hover:bg-slate-50'
                      }`}
                    >
                      <button
                        type="button"
                        onClick={() => selectConversation(conv.conversation_id)}
                        className="min-w-0 flex-1 text-left"
                      >
                        <p className="truncate font-semibold">{conv.title}</p>
                        <p className="mt-0.5 text-[11px] text-slate-500">
                          {conv.message_count} messages
                        </p>
                      </button>
                      <div className="flex shrink-0 items-center gap-0.5">
                        <button
                          type="button"
                          onClick={() => setRenameTarget(conv)}
                          className="rounded-md p-1.5 text-slate-400 transition hover:bg-white hover:text-slate-700"
                          aria-label="Rename conversation"
                        >
                          <Edit3 className="h-3.5 w-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={() => setDeleteTargetId(conv.conversation_id)}
                          className="rounded-md p-1.5 text-slate-400 transition hover:bg-white hover:text-rose-600"
                          aria-label="Delete conversation"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </li>
                  )
                })}
              </ul>
            )}
          </Card>
        </div>

        {/* Right column: Active chat panel */}
        <Card className="flex h-[680px] flex-col overflow-hidden lg:col-span-8">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 bg-slate-50/60 px-5 py-3.5">
            <div className="flex min-w-0 items-center gap-2.5">
              <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-[#0b1120] text-indigo-400">
                <Scale className="h-3.5 w-3.5" />
              </div>
              <div className="min-w-0">
                <h2 className="truncate text-sm font-semibold text-slate-900">
                  {activeConv?.title || 'New Legal Chat'}
                </h2>
                <p className="text-[11px] text-slate-500">{scopedDocsLabel}</p>
              </div>
            </div>
            <Badge tone="emerald" dot>
              Citations Required
            </Badge>
          </div>

          <div
            ref={messagesContainerRef}
            className="flex-1 space-y-5 overflow-y-auto px-5 py-5"
          >
            {!activeConv || activeConv.messages?.length === 0 ? (
              <div className="flex h-full flex-col items-center justify-center text-center">
                <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-indigo-50 text-indigo-600 ring-1 ring-indigo-100">
                  <BookOpen className="h-6 w-6" />
                </div>
                <p className="mt-4 text-sm font-semibold text-slate-900">
                  Ready for evidence-backed contract Q&amp;A
                </p>
                <p className="mt-1 max-w-md text-xs leading-relaxed text-slate-500">
                  Ask about termination notice, payment schedules, indemnification caps, or follow
                  up in context. Every claim maps strictly to verified excerpts.
                </p>

                {documents.length > 0 && (
                  <div className="mt-5 flex max-w-lg flex-wrap justify-center gap-2">
                    {SUGGESTED_PROMPTS.map((prompt) => (
                      <button
                        key={prompt}
                        type="button"
                        onClick={() => setQuestion(prompt)}
                        className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-white px-3 py-1.5 text-left text-[11px] font-medium text-slate-700 shadow-2xs transition hover:border-indigo-300 hover:bg-indigo-50/50 hover:text-indigo-900"
                      >
                        <Sparkles className="h-3 w-3 shrink-0 text-indigo-500" />
                        <span>{prompt}</span>
                      </button>
                    ))}
                  </div>
                )}
              </div>
            ) : (
              <>
                {activeConv.messages.map((msg) => {
                  const isUser = msg.role === 'user'
                  return (
                    <div
                      key={msg.message_id}
                      className={`flex flex-col ${isUser ? 'items-end' : 'items-start'}`}
                    >
                      <div
                        className={`max-w-[90%] rounded-2xl px-4 py-3.5 text-sm shadow-2xs sm:max-w-[85%] ${
                          isUser
                            ? 'rounded-br-sm bg-indigo-600 text-white'
                            : 'rounded-bl-sm border border-slate-200/90 bg-white text-slate-900'
                        }`}
                      >
                        {!isUser && (
                          <div className="mb-2 flex items-center gap-1.5 text-[11px] font-semibold text-indigo-600">
                            <Scale className="h-3 w-3" />
                            <span>LexGuard Assistant</span>
                          </div>
                        )}

                        {isUser ? (
                          <p className="leading-relaxed whitespace-pre-wrap">{msg.content}</p>
                        ) : (
                          <MarkdownContent content={msg.content} />
                        )}

                        {!isUser && msg.insufficient_evidence && (
                          <div className="mt-3 flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
                            <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-600" />
                            <span>
                              Insufficient document evidence observed for a definitive answer.
                            </span>
                          </div>
                        )}

                        {!isUser && msg.warnings?.length > 0 && (
                          <div className="mt-2.5 space-y-1 rounded-lg border border-amber-200/80 bg-amber-50/50 px-3 py-2 text-xs text-amber-800">
                            {msg.warnings.map((w, idx) => (
                              <p key={idx}>Note: {w}</p>
                            ))}
                          </div>
                        )}

                        {!isUser && msg.citations?.length > 0 && (
                          <div className="mt-3.5 border-t border-slate-100 pt-3">
                            <p className="mb-2 text-[11px] font-semibold tracking-wider text-slate-500 uppercase">
                              Verified Sources ({msg.citations.length})
                            </p>
                            <div className="flex flex-wrap gap-1.5">
                              {msg.citations.map((c) => (
                                <Link
                                  key={`${c.source_id}-${c.chunk_id}`}
                                  to={`/documents/${c.document_id}`}
                                  className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-200/80 bg-indigo-50/50 px-2.5 py-1 text-[11px] font-medium text-indigo-800 transition hover:border-indigo-300 hover:bg-indigo-100/70"
                                >
                                  <strong className="font-mono">[{c.source_id}]</strong>
                                  <span className="max-w-[160px] truncate">{c.filename}</span>
                                  <span className="text-indigo-500">•</span>
                                  <span>{c.page_locator}</span>
                                  <ExternalLink className="h-2.5 w-2.5 opacity-70" />
                                </Link>
                              ))}
                            </div>

                            {msg.supporting_evidence?.length > 0 && (
                              <button
                                type="button"
                                onClick={() =>
                                  setExpandedEvidenceMsgId(
                                    expandedEvidenceMsgId === msg.message_id
                                      ? null
                                      : msg.message_id,
                                  )
                                }
                                className="mt-2.5 inline-flex items-center gap-1 text-xs font-semibold text-indigo-600 hover:text-indigo-700"
                              >
                                {expandedEvidenceMsgId === msg.message_id ? (
                                  <>
                                    <ChevronUp className="h-3.5 w-3.5" />
                                    <span>Hide supporting excerpts</span>
                                  </>
                                ) : (
                                  <>
                                    <ChevronDown className="h-3.5 w-3.5" />
                                    <span>
                                      Show {msg.supporting_evidence.length} supporting excerpt(s)
                                    </span>
                                  </>
                                )}
                              </button>
                            )}

                            {expandedEvidenceMsgId === msg.message_id && (
                              <div className="mt-2.5 space-y-2">
                                {msg.supporting_evidence.map((ev) => (
                                  <div
                                    key={`${ev.source_id}-${ev.chunk_id}`}
                                    className="rounded-xl border border-slate-200 bg-slate-50/80 p-3 text-xs text-slate-700"
                                  >
                                    <div className="mb-1 flex flex-wrap items-center justify-between gap-2">
                                      <p className="font-semibold text-slate-900">
                                        [{ev.source_id}] {ev.filename} ({ev.page_locator}
                                        {ev.section_heading ? ` • ${ev.section_heading}` : ''})
                                      </p>
                                      {ev.document_id && (
                                        <Link
                                          to={`/documents/${ev.document_id}`}
                                          className="text-[11px] font-semibold text-indigo-600 hover:underline"
                                        >
                                          View document
                                        </Link>
                                      )}
                                    </div>
                                    <p className="leading-relaxed italic text-slate-600">
                                      “{ev.excerpt}”
                                    </p>
                                  </div>
                                ))}
                              </div>
                            )}
                          </div>
                        )}
                      </div>
                    </div>
                  )
                })}
                {sending && (
                  <div className="flex items-start">
                    <div className="inline-flex items-center gap-2 rounded-2xl rounded-bl-sm border border-slate-200 bg-white px-4 py-3 text-xs font-medium text-slate-600 shadow-2xs">
                      <Loader2 className="h-3.5 w-3.5 animate-spin text-indigo-600" />
                      <span>Retrieving evidence chunks and verifying citations…</span>
                    </div>
                  </div>
                )}
              </>
            )}
          </div>

          <form
            onSubmit={handleSend}
            className="flex items-center gap-2.5 border-t border-slate-100 bg-slate-50/60 p-3.5 sm:p-4"
          >
            <input
              type="text"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="Ask a question about your selected contracts…"
              className="flex-1 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:ring-3 focus:ring-indigo-500/15 focus:outline-none"
            />
            <Button
              type="submit"
              variant="primary"
              size="md"
              loading={sending}
              disabled={!question.trim()}
              icon={Send}
            >
              {sending ? 'Thinking…' : 'Ask'}
            </Button>
          </form>
        </Card>
      </div>

      <LegalDisclaimer />

      <PromptDialog
        open={Boolean(renameTarget)}
        onClose={() => setRenameTarget(null)}
        onSubmit={handleRenameSubmit}
        loading={renaming}
        title="Rename Conversation"
        label="Conversation Title"
        initialValue={renameTarget?.title || ''}
        placeholder="e.g. Employment Termination Review"
        confirmLabel="Save Title"
      />

      <ConfirmDialog
        open={Boolean(deleteTargetId)}
        onClose={() => setDeleteTargetId(null)}
        onConfirm={handleConfirmDeleteConversation}
        loading={deletingConv}
        title="Delete conversation?"
        confirmLabel="Delete Thread"
        message="Delete this conversation history and all stored Q&A messages permanently?"
      />
    </div>
  )
}
