import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  Send,
  Bot,
  User,
  FileText,
  ShieldCheck,
  Database,
  Plus, Search, Trash2, ChevronDown, MessageSquare,
} from "lucide-react";

import AgentInsights from "../components/chat/AgentInsights";
import BusinessEvidence from "../components/chat/BusinessEvidence";
import PageHeader from "../components/common/PageHeader";
import { chatWithKairo, getDocuments, createChatSession, getChatSessions, getChatSession, deleteChatSession } from "../services/api";

function Chat() {
  const [searchParams, setSearchParams] = useSearchParams();

  const [executionMode, setExecutionMode] = useState("multi_agent");
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const [documents, setDocuments] = useState([]);
  const [loadingDocuments, setLoadingDocuments] = useState(true);
  const [documentError, setDocumentError] = useState("");

  const sessionId = searchParams.get("session_id");
  const [sessions, setSessions] = useState([]);
  const [historyError, setHistoryError] = useState("");
  const [historyLoading, setHistoryLoading] = useState(true);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [historyFilter, setHistoryFilter] = useState("");
  const transcriptRef = useRef(null);
  const composerRef = useRef(null);
  const [restored, setRestored] = useState(null);
  const [sessionFailure, setSessionFailure] = useState(null);
  const [deleting, setDeleting] = useState(false);
  const sessionReady = !sessionId || restored?.id === sessionId;
  const sessionError = sessionId && sessionFailure?.id === sessionId
    ? sessionFailure.message : "";
  const messages = sessionId && sessionReady ? restored.messages || [] : [];
  const explicitScope = searchParams.get("document_id");
  const documentId = explicitScope === "all" ? null :
    explicitScope ?? (sessionReady && sessionId ? restored.document_id : null);
  const busy = loading || deleting;
  const filteredSessions = sessions.filter((session) =>
    (session.title || "New Chat").toLowerCase().includes(historyFilter.trim().toLowerCase())
  );
  const messageCount = messages.length;

  useEffect(() => {
    const transcript = transcriptRef.current;
    if (transcript) transcript.scrollTop = transcript.scrollHeight;
  }, [messageCount, sessionId, loading, sessionReady]);

  async function refreshHistory() {
    try {
      const result = await getChatSessions();
      setSessions(result.sessions || []);
      setHistoryError("");
    } catch (err) {
      setHistoryError(err.message);
    }
  }

  useEffect(() => {
    let active = true;
    getChatSessions().then(result => {
      if (active) setSessions(result.sessions || []);
    }).catch(err => {
      if (active) setHistoryError(err.message);
    }).finally(() => {
      if (active) setHistoryLoading(false);
    });
    // Keep initial loading distinct from an empty history.
    return () => { active = false; };
  }, []);

  useEffect(() => {
    let active = true;
    if (sessionId) {
      getChatSession(sessionId).then(session => {
        if (!active) return;
        setRestored(session);
        setSessionFailure(null);
      }).catch(err => {
        if (active) setSessionFailure({ id: sessionId, message: err.message });
      });
    }
    return () => { active = false; };
  }, [sessionId]);

  function navigateSession(id, scope) {
    if (id !== sessionId) {
      setRestored(null);
      setSessionFailure(null);
    }
    const params = {};
    if (id) params.session_id = id;
    if (scope !== undefined) params.document_id = scope ?? "all";
    setSearchParams(params);
  }

  async function removeSession(id) {
    if (busy || !window.confirm("Delete this conversation?")) return;
    setDeleting(true);
    try {
      await deleteChatSession(id);
      if (id === sessionId) navigateSession(null);
      await refreshHistory();
    } catch (err) {
      setHistoryError(err.message);
    } finally {
      setDeleting(false);
    }
  }

  const indexedDocuments = documents.filter(
    (document) => document.indexed
  );

  const selectedDocument = indexedDocuments.find(
    (document) => document.document_id === documentId
  );

  const invalidScope =
    documentId !== null && !selectedDocument;

  const scopeLabel =
    documentId === null
      ? "All Enterprise Knowledge"
      : selectedDocument?.filename || "Unavailable document";

  const scopeReady =
    !loadingDocuments && !documentError && !invalidScope && sessionReady && !sessionError && !deleting;

  useEffect(() => {
    let active = true;

    async function loadDocuments() {
      try {
        const result = await getDocuments();

        if (active) {
          setDocuments(result.documents || []);
        }
      } catch (err) {
        if (active) {
          setDocumentError(
            err.message || "Unable to load knowledge sources."
          );
        }
      } finally {
        if (active) {
          setLoadingDocuments(false);
        }
      }
    }

    loadDocuments();

    return () => {
      active = false;
    };
  }, []);

  const handleScopeChange = (event) => {
    navigateSession(sessionId, event.target.value || null);
    setError("");
  };

  const handleSend = async (event) => {
    event.preventDefault();
    const query = input.trim();
    if (!query || busy || !scopeReady) return;
    setError("");
    setLoading(true);
    let id = sessionId;
    try {
      if (!id) {
        const session = await createChatSession(documentId);
        id = session.id;
      }
      await chatWithKairo(query, 3, documentId, id, executionMode);
      const session = await getChatSession(id);
      setInput("");
      if (id !== sessionId) {
        navigateSession(id, documentId);
      } else {
        setRestored(session);
        setSessionFailure(null);
      }
    } catch (err) {
      setError(err.message || "Unable to complete the request.");
      if (id && id !== sessionId) navigateSession(id, documentId);
    } finally {
      await refreshHistory();
      setLoading(false);
    }
  };

  function selectConversation(id) {
    setInput("");
    setError("");
    setHistoryOpen(false);
    navigateSession(id);
  }

  const selectClass = "w-full min-w-0 rounded-lg border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-800 focus:border-blue-500 disabled:opacity-60";

  return (
    <div className="mx-auto max-w-[1600px] p-4 sm:p-6 lg:p-8">
      <PageHeader title="Chat" description="Ask questions using document knowledge and controlled enterprise business tools." />

      <div className="grid min-w-0 gap-4 xl:grid-cols-[248px_minmax(0,1fr)]">
        <aside className="min-w-0 self-start overflow-hidden rounded-2xl border border-slate-200 bg-white">
          <div className="flex items-center justify-between gap-2 p-4">
            <h2 className="text-sm font-semibold text-slate-900">Conversations</h2>
            <button type="button" disabled={busy} onClick={() => selectConversation(null)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3 py-2 text-xs font-semibold text-white hover:bg-blue-700 disabled:opacity-50">
              <Plus size={15} aria-hidden="true" /> New chat
            </button>
          </div>
          <button type="button" onClick={() => setHistoryOpen((value) => !value)}
            aria-expanded={historyOpen} aria-controls="conversation-history"
            className="flex w-full items-center justify-between border-t border-slate-100 px-4 py-3 text-sm text-slate-600 xl:hidden">
            {historyOpen ? "Hide history" : "Show history"} <ChevronDown size={16} className={historyOpen ? "rotate-180" : ""} aria-hidden="true" />
          </button>
          <div id="conversation-history" className={`${historyOpen ? "block" : "hidden"} border-t border-slate-100 p-3 xl:block`}>
            <label className="flex items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2.5">
              <Search size={15} className="shrink-0 text-slate-400" aria-hidden="true" />
              <input type="search" aria-label="Search conversations" value={historyFilter}
                onChange={(event) => setHistoryFilter(event.target.value)}
                placeholder="Search conversations"
                className="min-w-0 w-full bg-transparent text-xs text-slate-700 placeholder:text-slate-500" />
            </label>
            {historyError && <p role="alert" className="mt-3 text-xs text-red-700">{historyError}</p>}
            <div className="mt-3 max-h-56 space-y-1 overflow-y-auto xl:max-h-[65vh]">
              {filteredSessions.map((session) => (
                <div key={session.id} className={`group flex min-w-0 items-center gap-1 rounded-lg border p-2 ${session.id === sessionId ? "border-blue-200 bg-blue-50" : "border-transparent hover:bg-slate-50"}`}>
                  <button type="button" disabled={busy} onClick={() => selectConversation(session.id)}
                    aria-current={session.id === sessionId ? "true" : undefined}
                    className="flex min-w-0 flex-1 items-start gap-2 rounded text-left disabled:opacity-60">
                    <MessageSquare size={15} aria-hidden="true" className="mt-0.5 shrink-0 text-slate-500" />
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-xs font-semibold text-slate-800">{session.title || "New Chat"}</span>
                      <span className="mt-1 block text-[11px] text-slate-500">{session.message_count} messages</span>
                    </span>
                  </button>
                  <button type="button" disabled={busy} onClick={() => removeSession(session.id)}
                    title="Delete conversation" aria-label={`Delete ${session.title || "conversation"}`}
                    className="shrink-0 rounded-md p-2 text-slate-500 hover:bg-red-50 hover:text-red-700 disabled:opacity-50">
                    <Trash2 size={14} aria-hidden="true" />
                  </button>
                </div>
              ))}
              {historyLoading ? <p role="status" className="p-2 text-xs text-slate-500">Loading conversations…</p>
                : !historyError && filteredSessions.length === 0 && (
                  <p className="p-2 text-xs text-slate-500">{historyFilter.trim() ? "No matching conversations." : "No saved conversations yet."}</p>
                )}
            </div>
          </div>
        </aside>

        <section aria-label="Conversation" className="flex min-w-0 flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white">
          <div className="border-b border-slate-200 p-4 sm:px-5">
            <div className="flex min-w-0 flex-wrap items-start justify-between gap-2">
              <div className="min-w-0">
                <h2 className="break-words text-base font-semibold text-slate-900">{sessionId && sessionReady ? restored.title || "Conversation" : "New conversation"}</h2>
                {sessionId && sessionReady && <p className="mt-1 text-xs text-slate-500">{messages.length} saved messages</p>}
              </div>
            </div>
            <div className="mt-4 grid gap-3 sm:grid-cols-2">
              <label className="min-w-0">
                <span className="mb-1.5 flex items-center gap-1.5 text-xs font-medium text-slate-600"><Database size={14} aria-hidden="true" /> Knowledge scope</span>
                <select aria-label="Knowledge scope" value={documentId ?? ""} onChange={handleScopeChange}
                  disabled={busy || !sessionReady || loadingDocuments || !!documentError} className={selectClass}>
                  <option value="">All Enterprise Knowledge</option>
                  {invalidScope && documentId !== "" && <option value={documentId} disabled>Unavailable document</option>}
                  {indexedDocuments.map((document) => <option key={document.document_id} value={document.document_id}>{document.filename}</option>)}
                </select>
              </label>
              <label className="min-w-0">
                <span className="mb-1.5 block text-xs font-medium text-slate-600">Execution mode</span>
                <select aria-label="Execution mode" value={executionMode} onChange={(event) => setExecutionMode(event.target.value)}
                  disabled={busy} className={selectClass}>
                  <option value="multi_agent">Multi-Agent Enterprise AI</option>
                  <option value="standard">Standard RAG</option>
                </select>
              </label>
            </div>
            <div className="mt-3 text-xs leading-relaxed">
              {loadingDocuments ? <p role="status" className="text-slate-500">Loading knowledge sources…</p>
                : documentError ? <p role="alert" className="text-red-700">{documentError}</p>
                : invalidScope ? <p role="alert" className="text-red-700">The selected document is unavailable or not indexed. Please choose another knowledge source.</p>
                : <p className="flex items-start gap-1.5 text-slate-600"><ShieldCheck size={14} className="mt-0.5 shrink-0 text-blue-600" aria-hidden="true" /><span>{documentId === null ? `${indexedDocuments.length} indexed documents available` : `Retrieval restricted to ${scopeLabel}`}{documentId === null && executionMode === "multi_agent" ? " · Controlled business tools available for supported requests" : ""}</span></p>}
            </div>
          </div>

          <div ref={transcriptRef} className="min-h-[320px] max-h-[60vh] flex-1 overflow-y-auto overscroll-contain bg-[#f8fafc] px-3 py-5 sm:px-5 sm:py-6" aria-label="Conversation messages">
            {sessionError && <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{sessionError}</p>}
            {!sessionReady && !sessionError && <p role="status" className="text-sm text-slate-600">Restoring conversation…</p>}
            {sessionReady && !sessionError && messages.length === 0 && !loading && (
              <div className="mx-auto flex min-h-[280px] max-w-lg flex-col items-center justify-center text-center">
                <span className="flex h-14 w-14 items-center justify-center rounded-2xl bg-[#172554] text-white"><Bot size={27} aria-hidden="true" /></span>
                <h3 className="mt-4 text-xl font-semibold tracking-tight text-slate-900">What would you like to know?</h3>
                <p className="mt-2 text-sm leading-relaxed text-slate-600">Ask about your selected knowledge source, or use the enterprise mode to retrieve supported business records.</p>
                {documentId === null && executionMode === "multi_agent" && (
                  <div className="mt-5 grid w-full gap-2 text-left sm:grid-cols-2">
                    {["What is the annual leave entitlement?", "Check the status of EXP-1003."].map((query) => (
                      <button key={query} type="button" disabled={!scopeReady || busy} onClick={() => { setInput(query); composerRef.current?.focus(); }}
                        className="rounded-xl border border-slate-200 bg-white p-3 text-left text-xs font-medium leading-5 text-slate-700 hover:border-blue-300 hover:text-blue-700 disabled:opacity-50">
                        {query}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            )}

            <div className="mx-auto max-w-4xl space-y-5">
              {messages.map((message) => {
                const isUser = message.role === "user";
                return (
                  <article key={message.id} className={`flex min-w-0 gap-2 sm:gap-3 ${isUser ? "justify-end" : "justify-start"}`}>
                    {!isUser && <div className="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#172554] text-white"><Bot size={17} aria-hidden="true" /></div>}
                    <div className={`min-w-0 ${isUser ? "max-w-[90%] rounded-2xl rounded-tr-sm bg-blue-600 px-4 py-3 text-white" : "flex-1 rounded-2xl rounded-tl-sm border border-slate-200 bg-white p-4 sm:p-5 text-slate-900"}`}>
                      <div className="mb-2 flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1">
                        <span className={`text-xs font-semibold ${isUser ? "text-white" : "text-slate-800"}`}>{isUser ? "You" : "KAIRO"}</span>
                        {message.scope_label && <span className={`flex min-w-0 items-center gap-1 text-[11px] ${isUser ? "text-blue-100" : "text-slate-500"}`}><Database size={12} aria-hidden="true" className="shrink-0" /><span className="break-all">{message.scope_label}</span></span>}
                      </div>
                      <p className="whitespace-pre-wrap break-words text-sm leading-7">{message.content}</p>
                      {!isUser && (
                        <>
                          <BusinessEvidence sources={message.orchestration?.business_sources} />
                          <DocumentEvidence message={message} documents={documents} />
                          <AgentInsights data={message} />
                        </>
                      )}
                    </div>
                    {isUser && <div className="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-500"><User size={16} aria-hidden="true" /></div>}
                  </article>
                );
              })}
              {loading && (
                <div className="flex items-start gap-3" role="status">
                  <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#172554] text-white"><Bot size={17} aria-hidden="true" /></div>
                  <div className="flex items-center gap-3 rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-600">
                    <span className="flex gap-1" aria-hidden="true">{[0, 1, 2].map((dot) => <span key={dot} className="h-2 w-2 animate-pulse rounded-full bg-blue-500" style={{ animationDelay: `${dot * 150}ms` }} />)}</span>
                    KAIRO is processing your request…
                  </div>
                </div>
              )}
              {error && <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</p>}
            </div>
          </div>

          <div className="border-t border-slate-200 bg-white p-4 sm:px-5">
            <form onSubmit={handleSend} className="flex items-end gap-2 rounded-xl border border-slate-200 bg-slate-50 p-2 focus-within:border-blue-300">
              <textarea ref={composerRef} rows={2} value={input} onChange={(event) => setInput(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                    event.preventDefault();
                    event.currentTarget.form?.requestSubmit();
                  }
                }} aria-label="Your message" placeholder="Ask KAIRO…" disabled={busy || !scopeReady}
                className="min-w-0 flex-1 resize-y rounded-lg bg-transparent p-2.5 text-sm leading-6 text-slate-900 placeholder:text-slate-500 disabled:opacity-60" />
              <button type="submit" aria-label="Send message" disabled={!input.trim() || busy || !scopeReady}
                className="kairo-primary-action inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-lg transition disabled:cursor-not-allowed disabled:opacity-50">
                <Send size={18} aria-hidden="true" />
              </button>
            </form>
            <p className="mt-2 text-xs text-slate-500">Enter to send · Shift+Enter for a new line</p>
          </div>
        </section>
      </div>
    </div>
  );
}

function DocumentEvidence({ message, documents }) {
  if (!Array.isArray(message.sources) || !message.sources.length) return null;
  return (
    <section className="mt-5 border-t border-slate-100 pt-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="flex items-center gap-2 text-xs font-semibold text-slate-800"><FileText size={15} className="text-blue-600" aria-hidden="true" /> Document sources ({message.sources.length})</h3>
        <span className="flex items-center gap-1 text-xs text-emerald-700"><ShieldCheck size={14} aria-hidden="true" /> Validated citations</span>
      </div>
      <div className="mt-3 space-y-2">
        {message.sources.map((source, index) => {
          const fileName = source.filename || documents.find((doc) => doc.document_id === source.document_id)?.filename || (message.document_id === source.document_id ? message.scope_label : source.document_id);
          const pages = source.page_numbers || [];
          const quotations = Array.isArray(source.supporting_text) ? source.supporting_text : source.supporting_text ? [source.supporting_text] : [];
          const score = Number(source.score);
          return (
            <details key={`${source.document_id}-${source.chunk_id}-${index}`} className="group rounded-lg border border-slate-200 bg-slate-50/60">
              <summary className="flex cursor-pointer list-none items-center gap-2 rounded-lg p-3 [&::-webkit-details-marker]:hidden">
                <FileText size={16} className="shrink-0 text-blue-600" aria-hidden="true" />
                <span className="min-w-0 flex-1">
                  <span className="block break-all text-xs font-semibold text-slate-800">{fileName || "Document source"}</span>
                  <span className="mt-1 block break-words text-[11px] text-slate-600">{pages.length ? `Page${pages.length > 1 ? "s" : ""} ${pages.join(", ")}` : `Chunk ${source.chunk_id}`}</span>
                </span>
                <ChevronDown size={15} className="shrink-0 text-slate-500 transition group-open:rotate-180" aria-hidden="true" />
              </summary>
              <div className="border-t border-slate-200 p-3">
                <div className="flex flex-wrap justify-between gap-2 text-xs text-slate-600">
                  <span>Source {index + 1} · Chunk {source.chunk_id}</span>
                  {source.score != null && Number.isFinite(score) && <span>Retrieval score: {score.toFixed(2)}</span>}
                </div>
                {quotations.map((quote, quoteIndex) => <blockquote key={quoteIndex} className="mt-2 whitespace-pre-wrap break-words rounded-r-md border-l-2 border-blue-400 bg-white p-3 text-xs leading-relaxed text-slate-700">{quote}</blockquote>)}
              </div>
            </details>
          );
        })}
      </div>
    </section>
  );
}

export default Chat;
