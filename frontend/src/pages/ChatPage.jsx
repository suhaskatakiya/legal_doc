import { useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import {
  AlertCircle,
  ChevronDown,
  ChevronUp,
  Edit3,
  ExternalLink,
  FileText,
  Loader2,
  MessageSquarePlus,
  PanelLeft,
  Send,
  Sparkles,
  Trash2,
} from 'lucide-react'
import { BrandMark } from '../components/BrandLogo'
import { LegalDisclaimer, StatusBanner } from '../components/StatusBanner'
import {
  Badge,
  Button,
  Card,
  ConfirmDialog,
  MarkdownContent,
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
  const [pendingQuestion, setPendingQuestion] = useState('')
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
    if (el && (activeConv?.messages?.length > 0 || sending || pendingQuestion)) {
      el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' })
    }
  }, [activeConv?.messages?.length, sending, pendingQuestion])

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
    setPendingQuestion(cleanQ)
    setQuestion('')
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
      const [refreshedDetail, listRes] = await Promise.all([
        chatApi.getConversation(targetConvId),
        chatApi.listConversations(),
      ])
      setActiveConv(refreshedDetail)
      setConversations(listRes.conversations || [])
    } catch (err) {
      setQuestion((prev) => prev || cleanQ)
      setError(extractErrorMessage(err, 'Failed to generate grounded answer.'))
    } finally {
      setPendingQuestion('')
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
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-[28px] font-bold tracking-tight text-[#1f1f1f] sm:text-[32px]">
            AI Document Chat
          </h1>
          <p className="text-[15px] text-[#5f6368]">
            Conversational Q&amp;A grounded strictly in retrieved legal document excerpts.
          </p>
        </div>
        <div className="flex items-center gap-2.5">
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
        </div>
      </div>

      <StatusBanner type="error" message={error} onDismiss={() => setError('')} />

      <div className="grid gap-6 lg:grid-cols-12">
        {/* Left Gemini rail: Document Scope + Recent Conversations */}
        <div
          className={`space-y-4 lg:col-span-4 xl:col-span-3 lg:block ${showMobileRail ? 'block' : 'hidden'}`}
        >
          <div className="rounded-3xl border border-[#e1e6ef] bg-[#f8fafd] p-4">
            <div className="mb-3 flex items-center justify-between gap-2">
              <h2 className="text-[12.5px] font-semibold tracking-wider text-[#5f6368] uppercase">
                Document Scope ({selectedDocIds.length || 'All'})
              </h2>
              {selectedDocIds.length > 0 && (
                <button
                  type="button"
                  onClick={() => setSelectedDocIds([])}
                  className="text-[13px] font-semibold text-[#0b57d0] hover:underline"
                >
                  Use All
                </button>
              )}
            </div>
            {documents.length === 0 ? (
              <p className="text-[14.5px] text-[#5f6368]">
                No documents uploaded yet.{' '}
                <Link to="/upload" className="font-semibold text-[#0b57d0] hover:underline">
                  Upload one
                </Link>
              </p>
            ) : (
              <div className="max-h-48 space-y-1 overflow-y-auto pr-1">
                {documents.map((doc) => {
                  const checked = selectedDocIds.includes(doc.document_id)
                  return (
                    <label
                      key={doc.document_id}
                      className={`flex cursor-pointer items-center gap-2.5 rounded-full px-3 py-2 text-[14px] transition ${
                        checked
                          ? 'bg-[#d3e3fd] font-semibold text-[#041e49]'
                          : 'text-[#444746] hover:bg-[#e8eef7]'
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => toggleDocSelection(doc.document_id)}
                        className="h-4 w-4 rounded border-slate-300 text-[#0b57d0] focus:ring-[#1a73e8]"
                      />
                      <FileText className="h-4 w-4 shrink-0 opacity-70" />
                      <span className="truncate">{doc.filename}</span>
                    </label>
                  )
                })}
              </div>
            )}
          </div>

          <div className="rounded-3xl border border-[#e1e6ef] bg-[#f8fafd] p-4">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-[12.5px] font-semibold tracking-wider text-[#5f6368] uppercase">
                Conversations ({conversations.length})
              </h2>
            </div>

            {loading ? (
              <div className="space-y-2">
                <Skeleton className="h-12 w-full rounded-2xl" />
                <Skeleton className="h-12 w-full rounded-2xl" />
                <Skeleton className="h-12 w-full rounded-2xl" />
              </div>
            ) : conversations.length === 0 ? (
              <p className="rounded-2xl border border-dashed border-[#dde3ea] bg-white/60 p-4 text-center text-[14px] text-[#5f6368]">
                No conversations yet. Ask a question to start a cited thread.
              </p>
            ) : (
              <ul className="max-h-[410px] space-y-1.5 overflow-y-auto pr-1">
                {conversations.map((conv) => {
                  const isActive = activeConv?.conversation_id === conv.conversation_id
                  return (
                    <li
                      key={conv.conversation_id}
                      className={`group flex items-center justify-between gap-2 rounded-2xl px-3.5 py-2.5 text-[14px] transition ${
                        isActive
                          ? 'bg-[#d3e3fd] text-[#041e49]'
                          : 'text-[#1f1f1f] hover:bg-[#e8eef7]'
                      }`}
                    >
                      <button
                        type="button"
                        onClick={() => selectConversation(conv.conversation_id)}
                        className="min-w-0 flex-1 text-left"
                      >
                        <p className="truncate font-semibold">{conv.title}</p>
                        <p className="mt-0.5 text-[12.5px] opacity-75">
                          {conv.message_count} messages
                        </p>
                      </button>
                      <div className="flex shrink-0 items-center gap-0.5">
                        <button
                          type="button"
                          onClick={() => setRenameTarget(conv)}
                          className="rounded-full p-1.5 text-[#5f6368] transition hover:bg-white hover:text-[#1f1f1f]"
                          aria-label="Rename conversation"
                        >
                          <Edit3 className="h-4 w-4" />
                        </button>
                        <button
                          type="button"
                          onClick={() => setDeleteTargetId(conv.conversation_id)}
                          className="rounded-full p-1.5 text-[#5f6368] transition hover:bg-white hover:text-rose-600"
                          aria-label="Delete conversation"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </div>
                    </li>
                  )
                })}
              </ul>
            )}
          </div>
        </div>

        {/* Center Gemini Conversation Canvas */}
        <Card className="flex h-[720px] flex-col overflow-hidden rounded-3xl border-[#e1e6ef] bg-white lg:col-span-8 xl:col-span-9">
          {/* Minimal Gemini top thread header */}
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#eef2f6] px-6 py-3.5">
            <div className="flex min-w-0 items-center gap-3">
              <BrandMark size="sm" />
              <div className="min-w-0">
                <h2 className="truncate text-[17px] font-semibold text-[#1f1f1f]">
                  {activeConv?.title || 'New Legal Chat'}
                </h2>
                <p className="text-[13px] text-[#5f6368]">{scopedDocsLabel}</p>
              </div>
            </div>
            <Badge tone="emerald" dot>
              Citations Required
            </Badge>
          </div>

          {/* Scrollable centered conversational stream */}
          <div ref={messagesContainerRef} className="flex-1 overflow-y-auto px-4 py-6 sm:px-8">
            <div className="mx-auto max-w-3xl space-y-7">
              {(!activeConv || activeConv.messages?.length === 0) && !pendingQuestion ? (
                <div className="flex min-h-[420px] flex-col items-center justify-center py-6 text-center">
                  <BrandMark size="lg" />
                  <h3 className="gemini-gradient-text mt-5 text-[30px] leading-tight font-bold tracking-tight sm:text-[36px]">
                    Hello, what should we analyze?
                  </h3>
                  <p className="mt-2 max-w-xl text-[15.5px] leading-relaxed text-[#5f6368]">
                    Ask about termination notice, payment schedules, indemnification caps, or follow
                    up in context. Every claim maps strictly to verified excerpts.
                  </p>

                  {documents.length > 0 && (
                    <div className="mt-8 grid w-full gap-3 sm:grid-cols-3">
                      {SUGGESTED_PROMPTS.map((prompt) => (
                        <button
                          key={prompt}
                          type="button"
                          onClick={() => setQuestion(prompt)}
                          className="flex flex-col justify-between rounded-2xl border border-[#e1e6ef] bg-[#f8fafd] p-4 text-left text-[14px] leading-relaxed font-medium text-[#1f1f1f] transition hover:border-[#c2d4f8] hover:bg-[#f0f4f9]"
                        >
                          <span>{prompt}</span>
                          <span className="mt-3 inline-flex h-8 w-8 items-center justify-center rounded-full bg-white text-[#0b57d0] shadow-2xs">
                            <Sparkles className="h-4 w-4" />
                          </span>
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              ) : (
                <>
                  {activeConv.messages.map((msg) => {
                    const isUser = msg.role === 'user'
                    return isUser ? (
                      <div key={msg.message_id} className="flex justify-end">
                        <div className="max-w-[85%] rounded-[24px] rounded-tr-md bg-[#e9eef6] px-5 py-3.5 text-[15.5px] leading-relaxed text-[#1f1f1f] sm:max-w-[75%]">
                          <p className="whitespace-pre-wrap">{msg.content}</p>
                        </div>
                      </div>
                    ) : (
                      <div key={msg.message_id} className="flex items-start gap-3.5">
                        <BrandMark size="sm" className="mt-0.5" />
                        <div className="min-w-0 flex-1 space-y-3 text-[16px] text-[#1f1f1f]">
                          <MarkdownContent content={msg.content} />

                          {msg.insufficient_evidence && (
                            <div className="flex items-start gap-2.5 rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-[14.5px] text-amber-900">
                              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
                              <span>
                                Insufficient document evidence observed for a definitive answer.
                              </span>
                            </div>
                          )}

                          {msg.warnings?.length > 0 && (
                            <div className="space-y-1 rounded-2xl border border-amber-200/80 bg-amber-50/50 px-4 py-3 text-[14px] text-amber-800">
                              {msg.warnings.map((w, idx) => (
                                <p key={idx}>Note: {w}</p>
                              ))}
                            </div>
                          )}

                          {msg.citations?.length > 0 && (
                            <div className="pt-2">
                              <p className="mb-2 text-[12.5px] font-semibold tracking-wider text-[#5f6368] uppercase">
                                Verified Sources ({msg.citations.length})
                              </p>
                              <div className="flex flex-wrap gap-2">
                                {msg.citations.map((c) => (
                                  <Link
                                    key={`${c.source_id}-${c.chunk_id}`}
                                    to={`/documents/${c.document_id}`}
                                    className="inline-flex items-center gap-1.5 rounded-full border border-[#dde3ea] bg-[#f8fafd] px-3.5 py-1.5 text-[13.5px] font-medium text-[#0b57d0] transition hover:border-[#c2d4f8] hover:bg-[#e8f0fe]"
                                  >
                                    <strong className="font-mono">[{c.source_id}]</strong>
                                    <span className="max-w-[180px] truncate">{c.filename}</span>
                                    <span className="text-slate-400">•</span>
                                    <span className="text-[#444746]">{c.page_locator}</span>
                                    <ExternalLink className="h-3 w-3 opacity-70" />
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
                                  className="mt-3 inline-flex items-center gap-1.5 text-[14px] font-semibold text-[#0b57d0] hover:underline"
                                >
                                  {expandedEvidenceMsgId === msg.message_id ? (
                                    <>
                                      <ChevronUp className="h-4 w-4" />
                                      <span>Hide supporting excerpts</span>
                                    </>
                                  ) : (
                                    <>
                                      <ChevronDown className="h-4 w-4" />
                                      <span>
                                        Show {msg.supporting_evidence.length} supporting excerpt(s)
                                      </span>
                                    </>
                                  )}
                                </button>
                              )}

                              {expandedEvidenceMsgId === msg.message_id && (
                                <div className="mt-3 space-y-2.5">
                                  {msg.supporting_evidence.map((ev) => (
                                    <div
                                      key={`${ev.source_id}-${ev.chunk_id}`}
                                      className="rounded-2xl border border-[#e1e6ef] bg-[#f8fafd] p-4 text-[14.5px] text-[#444746]"
                                    >
                                      <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2">
                                        <p className="font-semibold text-[#1f1f1f]">
                                          [{ev.source_id}] {ev.filename} ({ev.page_locator}
                                          {ev.section_heading ? ` • ${ev.section_heading}` : ''})
                                        </p>
                                        {ev.document_id && (
                                          <Link
                                            to={`/documents/${ev.document_id}`}
                                            className="text-[13.5px] font-semibold text-[#0b57d0] hover:underline"
                                          >
                                            View document
                                          </Link>
                                        )}
                                      </div>
                                      <p className="leading-relaxed italic text-[#5f6368]">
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
                  {sending && pendingQuestion && (
                    <div className="flex justify-end">
                      <div className="max-w-[85%] rounded-[24px] rounded-tr-md bg-[#e9eef6] px-5 py-3.5 text-[15.5px] leading-relaxed text-[#1f1f1f] sm:max-w-[75%]">
                        <p className="whitespace-pre-wrap">{pendingQuestion}</p>
                      </div>
                    </div>
                  )}
                  {sending && (
                    <div className="flex items-start gap-3.5">
                      <BrandMark size="sm" className="mt-0.5 animate-pulse" />
                      <div className="inline-flex items-center gap-2.5 rounded-full border border-[#e1e6ef] bg-[#f8fafd] px-4 py-2.5 text-[14.5px] font-medium text-[#444746]">
                        <Loader2 className="h-4 w-4 animate-spin text-[#0b57d0]" />
                        <span>Retrieving evidence chunks and verifying citations…</span>
                      </div>
                    </div>
                  )}
                </>
              )}
            </div>
          </div>

          {/* Floating Gemini-style Prompt Capsule */}
          <div className="px-4 pt-2 pb-4 sm:px-8 sm:pb-5">
            <form
              onSubmit={handleSend}
              className="mx-auto max-w-3xl rounded-[28px] border border-[#e1e6ef] bg-[#f0f4f9] px-4 py-2.5 transition-all focus-within:border-[#c2d4f8] focus-within:bg-white focus-within:shadow-[var(--shadow-elevated)]"
            >
              <div className="flex items-center gap-3">
                <input
                  type="text"
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  placeholder="Ask a question about your selected contracts…"
                  className="min-w-0 flex-1 bg-transparent px-2 py-2 text-[16px] text-[#1f1f1f] placeholder:text-[#5f6368] focus:outline-none"
                />
                <Button
                  type="submit"
                  variant="primary"
                  size="md"
                  loading={sending}
                  disabled={!question.trim()}
                  icon={Send}
                  className="shrink-0"
                >
                  {sending ? 'Thinking…' : 'Ask'}
                </Button>
              </div>
              <div className="mt-1 flex flex-wrap items-center justify-between gap-2 px-2 pb-0.5 text-[12.5px] text-[#5f6368]">
                <span>Scope: {scopedDocsLabel}</span>
                <span>Grounded in uploaded chunks only</span>
              </div>
            </form>
          </div>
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
