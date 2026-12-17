import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  AlertCircle,
  BookOpen,
  Edit3,
  MessageSquarePlus,
  Send,
  Trash2,
} from 'lucide-react'
import { LegalDisclaimer, StatusBanner } from '../components/StatusBanner'
import { chatApi, documentsApi, extractErrorMessage } from '../services/api'

export function ChatPage() {
  const [searchParams] = useSearchParams()
  const initialDoc = searchParams.get('doc')

  const [documents, setDocuments] = useState([])
  const [selectedDocIds, setSelectedDocIds] = useState(initialDoc ? [initialDoc] : [])
  const [conversations, setConversations] = useState([])
  const [activeConv, setActiveConv] = useState(null)
  const [question, setQuestion] = useState('')
  const [sending, setSending] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [expandedEvidenceMsgId, setExpandedEvidenceMsgId] = useState(null)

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

  const selectConversation = async (convId) => {
    setError('')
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

  const handleRenameConversation = async (conv) => {
    const nextTitle = window.prompt('Rename conversation:', conv.title)
    if (!nextTitle || !nextTitle.trim()) return
    try {
      const updated = await chatApi.renameConversation(conv.conversation_id, nextTitle.trim())
      setConversations((prev) =>
        prev.map((c) =>
          c.conversation_id === updated.conversation_id ? { ...c, title: updated.title } : c,
        ),
      )
      if (activeConv?.conversation_id === updated.conversation_id) {
        setActiveConv(updated)
      }
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to rename conversation.'))
    }
  }

  const handleDeleteConversation = async (convId) => {
    if (!window.confirm('Delete this conversation history permanently?')) return
    try {
      await chatApi.deleteConversation(convId)
      const remaining = conversations.filter((c) => c.conversation_id !== convId)
      setConversations(remaining)
      if (activeConv?.conversation_id === convId) {
        if (remaining.length > 0) {
          await selectConversation(remaining[0].conversation_id)
        } else {
          setActiveConv(null)
        }
      }
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to delete conversation.'))
    }
  }

  const toggleDocSelection = (docId) => {
    setSelectedDocIds((prev) =>
      prev.includes(docId) ? prev.filter((id) => id !== docId) : [...prev, docId],
    )
  }

  const handleSend = async (e) => {
    e.preventDefault()
    const cleanQ = question.trim()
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

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">AI Document Chat</h1>
          <p className="mt-1 text-sm text-slate-600">
            Ask multi-turn questions grounded strictly in your uploaded contracts.
          </p>
        </div>
        <button
          type="button"
          onClick={handleNewConversation}
          className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
        >
          <MessageSquarePlus className="h-4 w-4" />
          <span>New Conversation</span>
        </button>
      </div>

      <StatusBanner type="error" message={error} onDismiss={() => setError('')} />

      <div className="grid gap-5 lg:grid-cols-12">
        {/* Left column: Conversations + Document filter */}
        <div className="space-y-4 lg:col-span-4">
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
            <h2 className="mb-2 text-xs font-semibold tracking-wide text-slate-600 uppercase">
              Document Scope ({selectedDocIds.length || 'All'})
            </h2>
            {documents.length === 0 ? (
              <p className="text-xs text-slate-500">No documents uploaded yet.</p>
            ) : (
              <div className="max-h-40 space-y-1.5 overflow-y-auto pr-1">
                {documents.map((doc) => (
                  <label
                    key={doc.document_id}
                    className="flex cursor-pointer items-center gap-2 rounded-md px-2 py-1 text-xs hover:bg-slate-50"
                  >
                    <input
                      type="checkbox"
                      checked={selectedDocIds.includes(doc.document_id)}
                      onChange={() => toggleDocSelection(doc.document_id)}
                      className="rounded border-slate-300 text-indigo-600"
                    />
                    <span className="truncate font-medium text-slate-800">{doc.filename}</span>
                  </label>
                ))}
              </div>
            )}
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
            <h2 className="mb-3 text-xs font-semibold tracking-wide text-slate-600 uppercase">
              Conversations ({conversations.length})
            </h2>
            {loading ? (
              <p className="text-xs text-slate-500">Loading history…</p>
            ) : conversations.length === 0 ? (
              <p className="text-xs text-slate-500">
                No conversations yet. Ask a question to start one.
              </p>
            ) : (
              <ul className="max-h-80 space-y-1.5 overflow-y-auto pr-1">
                {conversations.map((conv) => {
                  const isActive = activeConv?.conversation_id === conv.conversation_id
                  return (
                    <li
                      key={conv.conversation_id}
                      className={`group flex items-center justify-between gap-2 rounded-lg px-3 py-2 text-xs ${
                        isActive ? 'bg-indigo-50 text-indigo-900' : 'hover:bg-slate-50'
                      }`}
                    >
                      <button
                        type="button"
                        onClick={() => selectConversation(conv.conversation_id)}
                        className="min-w-0 flex-1 text-left"
                      >
                        <p className="truncate font-semibold">{conv.title}</p>
                        <p className="text-[11px] text-slate-500">
                          {conv.message_count} messages
                        </p>
                      </button>
                      <div className="flex shrink-0 items-center gap-1">
                        <button
                          type="button"
                          onClick={() => handleRenameConversation(conv)}
                          className="rounded p-1 text-slate-400 hover:bg-white hover:text-slate-700"
                          aria-label="Rename conversation"
                        >
                          <Edit3 className="h-3.5 w-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDeleteConversation(conv.conversation_id)}
                          className="rounded p-1 text-slate-400 hover:bg-white hover:text-rose-600"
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
          </div>
        </div>

        {/* Right column: Active chat messages */}
        <div className="flex h-[650px] flex-col rounded-xl border border-slate-200 bg-white shadow-xs lg:col-span-8">
          <div className="border-b border-slate-200 px-5 py-3.5">
            <h2 className="text-sm font-semibold text-slate-900">
              {activeConv?.title || 'New Legal Chat'}
            </h2>
          </div>

          <div className="flex-1 space-y-4 overflow-y-auto p-5">
            {!activeConv || activeConv.messages?.length === 0 ? (
              <div className="flex h-full flex-col items-center justify-center text-center text-sm text-slate-500">
                <BookOpen className="mb-2 h-8 w-8 text-slate-300" />
                <p className="font-medium text-slate-700">Ready for evidence-backed Q&A</p>
                <p className="mt-1 max-w-md text-xs">
                  Ask about termination notice, payment terms, indemnification caps, or follow-up
                  clarifications. Every answer cites retrieved clauses.
                </p>
              </div>
            ) : (
              activeConv.messages.map((msg) => (
                <div
                  key={msg.message_id}
                  className={`flex flex-col ${
                    msg.role === 'user' ? 'items-end' : 'items-start'
                  }`}
                >
                  <div
                    className={`max-w-[88%] rounded-2xl px-4 py-3 text-sm leading-relaxed ${
                      msg.role === 'user'
                        ? 'bg-indigo-600 text-white'
                        : 'border border-slate-200 bg-slate-50 text-slate-900'
                    }`}
                  >
                    <p className="whitespace-pre-wrap">{msg.content}</p>

                    {msg.role === 'assistant' && msg.insufficient_evidence && (
                      <div className="mt-2.5 flex items-center gap-1.5 rounded-md border border-amber-200 bg-amber-50 px-2.5 py-1.5 text-xs text-amber-800">
                        <AlertCircle className="h-3.5 w-3.5 shrink-0" />
                        <span>Insufficient document evidence observed for a definitive answer.</span>
                      </div>
                    )}

                    {msg.role === 'assistant' && msg.warnings?.length > 0 && (
                      <div className="mt-2 space-y-1 text-xs text-amber-700">
                        {msg.warnings.map((w, idx) => (
                          <p key={idx}>Note: {w}</p>
                        ))}
                      </div>
                    )}

                    {msg.role === 'assistant' && msg.citations?.length > 0 && (
                      <div className="mt-3 border-t border-slate-200 pt-2.5">
                        <p className="mb-1.5 text-[11px] font-semibold tracking-wide text-slate-500 uppercase">
                          Verified Sources ({msg.citations.length})
                        </p>
                        <div className="flex flex-wrap gap-1.5">
                          {msg.citations.map((c) => (
                            <span
                              key={`${c.source_id}-${c.chunk_id}`}
                              className="inline-flex items-center gap-1 rounded-md border border-indigo-200 bg-white px-2 py-0.5 text-[11px] font-medium text-indigo-800"
                            >
                              <strong>[{c.source_id}]</strong> {c.filename} • {c.page_locator}
                            </span>
                          ))}
                        </div>
                        {msg.supporting_evidence?.length > 0 && (
                          <button
                            type="button"
                            onClick={() =>
                              setExpandedEvidenceMsgId(
                                expandedEvidenceMsgId === msg.message_id ? null : msg.message_id,
                              )
                            }
                            className="mt-2 text-xs font-semibold text-indigo-600 hover:underline"
                          >
                            {expandedEvidenceMsgId === msg.message_id
                              ? 'Hide supporting excerpts'
                              : `Show ${msg.supporting_evidence.length} supporting excerpt(s)`}
                          </button>
                        )}
                        {expandedEvidenceMsgId === msg.message_id && (
                          <div className="mt-2 space-y-2">
                            {msg.supporting_evidence.map((ev) => (
                              <div
                                key={`${ev.source_id}-${ev.chunk_id}`}
                                className="rounded-lg border border-slate-200 bg-white p-2.5 text-xs text-slate-700"
                              >
                                <p className="mb-1 font-semibold text-slate-900">
                                  [{ev.source_id}] {ev.filename} ({ev.page_locator}
                                  {ev.section_heading ? ` • ${ev.section_heading}` : ''})
                                </p>
                                <p className="italic">“{ev.excerpt}”</p>
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>

          <form
            onSubmit={handleSend}
            className="flex items-center gap-3 border-t border-slate-200 p-4"
          >
            <input
              type="text"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="Ask a question about your selected contracts…"
              className="flex-1 rounded-lg border border-slate-300 px-3.5 py-2.5 text-sm focus:border-indigo-500 focus:outline-none"
            />
            <button
              type="submit"
              disabled={sending || !question.trim()}
              className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60"
            >
              <Send className="h-4 w-4" />
              <span>{sending ? 'Thinking…' : 'Ask'}</span>
            </button>
          </form>
        </div>
      </div>

      <LegalDisclaimer />
    </div>
  )
}
