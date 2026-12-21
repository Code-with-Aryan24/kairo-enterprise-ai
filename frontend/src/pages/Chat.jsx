import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  Send,
  Bot,
  User,
  FileText,
  ShieldCheck,
  Database,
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
    });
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

  return (
    <div className="p-4 sm:p-6 lg:p-8">
      <PageHeader
        title="Chat"
        description="Ask KAIRO questions using your enterprise knowledge."
      />

      <div className="mt-6 grid gap-4 lg:grid-cols-[240px_minmax(0,1fr)]">
        <aside className="self-start rounded-xl border border-slate-200 bg-white p-4">
          <h2 className="font-semibold text-slate-900">Chat History</h2>
          <button type="button" disabled={busy} onClick={() => {
            setInput(""); setError(""); navigateSession(null);
          }} className="mt-3 w-full rounded-lg bg-blue-600 px-3 py-2 text-sm text-white disabled:opacity-50">+ New Chat</button>
          {historyError && <p className="mt-2 text-xs text-red-600">{historyError}</p>}
          <div className="mt-3 max-h-[600px] space-y-2 overflow-y-auto">
            {sessions.map(session => (
              <div key={session.id} className={`flex items-center gap-2 rounded-lg p-2 ${session.id === sessionId ? "bg-blue-50" : "bg-slate-50"}`}>
                <button type="button" disabled={busy} onClick={() => { setInput(""); setError(""); navigateSession(session.id); }} className="min-w-0 flex-1 text-left text-sm">
                  <span className="block truncate font-medium">{session.title}</span>
                  <span className="text-xs text-slate-500">{session.message_count} messages</span>
                </button>
                <button type="button" disabled={busy} onClick={() => removeSession(session.id)} className="text-xs text-red-600" aria-label={`Delete ${session.title}`}>Delete</button>
              </div>
            ))}
            {!sessions.length && <p className="text-xs text-slate-500">No saved conversations yet.</p>}
          </div>
        </aside>
        <div className="min-w-0">
          {sessionError && <p className="mb-3 text-sm text-red-600">{sessionError}</p>}
          {!sessionReady && !sessionError && <p className="mb-3 text-sm text-slate-500">Restoring conversation...</p>}
      {/* Knowledge scope */}
      <div className="mt-6 rounded-xl border border-slate-200 bg-white p-5">
        <div className="flex items-center gap-2">
          <Database size={18} className="text-blue-600" />

          <h2 className="text-sm font-semibold text-slate-900">
            Knowledge Scope
          </h2>
        </div>

        <p className="mt-1 text-sm text-slate-500">
          Choose the knowledge source KAIRO should search.
        </p>

        <select
          aria-label="Knowledge scope"
          value={documentId ?? ""}
          onChange={handleScopeChange}
          disabled={busy || !sessionReady || loadingDocuments || !!documentError}
          className="mt-3 w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm outline-none focus:border-blue-500"
        >
          <option value="">
            All Enterprise Knowledge
          </option>

          {invalidScope && documentId !== "" && (
            <option value={documentId} disabled>
              Unavailable document
            </option>
          )}

          {indexedDocuments.map((document) => (
            <option
              key={document.document_id}
              value={document.document_id}
            >
              {document.filename}
            </option>
          ))}
        </select>

        {loadingDocuments ? (
          <p className="mt-3 text-xs text-slate-500">
            Loading knowledge sources...
          </p>
        ) : documentError ? (
          <p className="mt-3 text-sm text-red-600">
            {documentError}
          </p>
        ) : invalidScope ? (
          <p className="mt-3 text-sm text-red-600">
            The selected document is unavailable or not indexed.
            Please choose another knowledge source.
          </p>
        ) : (
          <div className="mt-3 flex items-center gap-2 text-xs text-blue-700">
            <ShieldCheck size={15} />

            <span>
              {documentId === null
                ? `Searching across ${indexedDocuments.length} indexed documents`
                : `Retrieval restricted to ${scopeLabel}`}
            </span>
          </div>
        )}
      </div>

      {/* Chat container */}
      <div className="mt-6 flex min-h-[600px] flex-col overflow-hidden rounded-xl border border-slate-200 bg-white">

        {/* Chat messages */}
        <div className="flex-1 space-y-6 overflow-y-auto p-5 sm:p-6">

          {sessionReady && !sessionError && messages.length === 0 && (
            <div className="flex min-h-[380px] items-center justify-center">
              <div className="max-w-md text-center">

                <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-full bg-blue-50">
                  <Bot size={28} className="text-blue-600" />
                </div>

                <h2 className="mt-4 text-lg font-semibold text-slate-900">
                  Ask KAIRO
                </h2>

                <p className="mt-2 text-sm leading-6 text-slate-500">
                  Ask questions about your selected knowledge source.
                  KAIRO will retrieve relevant information and generate
                  a grounded response.
                </p>

                <p className="mt-3 text-xs font-medium text-blue-600">
                  Active scope: {scopeLabel}
                </p>

              </div>
            </div>
          )}

          {messages.map((message) => (
            <div
              key={message.id}
              className={`flex gap-3 ${
                message.role === "user"
                  ? "justify-end"
                  : "justify-start"
              }`}
            >

              {message.role === "assistant" && (
                <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-blue-50">
                  <Bot size={18} className="text-blue-600" />
                </div>
              )}

              <div
                className={`min-w-0 max-w-[85%] rounded-xl px-4 py-3 ${
                  message.role === "user"
                    ? "bg-blue-600 text-white"
                    : "bg-slate-100 text-slate-800"
                }`}
              >

                {/* Original message scope */}
                <div
                  className={`mb-2 flex items-center gap-1 break-all text-xs ${
                    message.role === "user"
                      ? "text-blue-100"
                      : "text-slate-500"
                  }`}
                >
                  <Database size={12} className="shrink-0" />
                  <span>{message.scope_label}</span>
                </div>

                {/* Message content */}
                <div className="flex items-start gap-2">

                  {message.role === "user" && (
                    <User size={16} className="mt-0.5 shrink-0" />
                  )}

                  <p className="whitespace-pre-wrap break-words text-sm leading-6">
                    {message.content}
                  </p>

                </div>

                {message.role === "assistant" && (
                  <>
                    <AgentInsights data={message} />
                    <BusinessEvidence sources={message.orchestration?.business_sources} />
                  </>
                )}

                {/* Supporting sources */}
                {message.role === "assistant" &&
                  message.sources?.length > 0 && (

                    <div className="mt-4 border-t border-slate-200 pt-3">

                      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">

                        <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                          Supporting Document Sources
                        </p>

                        <div className="flex items-center gap-1 text-xs text-emerald-700">
                          <ShieldCheck size={14} />
                          <span>Validated evidence</span>
                        </div>

                      </div>

                      <div className="space-y-3">

                        {message.sources.map((source, index) => {

                          const pageNumbers =
                            source.page_numbers || [];

                          const supportingTexts = Array.isArray(source.supporting_text) ? source.supporting_text : source.supporting_text ? [source.supporting_text] : [];

                          const score = Number(source.score);

                          return (
                            <div
                              key={`${source.document_id}-${source.chunk_id}`}
                              className="rounded-lg border border-slate-200 bg-white p-3"
                            >

                              {/* Source document */}
                              <div className="flex items-start gap-2">

                                <FileText
                                  size={16}
                                  className="mt-0.5 shrink-0 text-blue-600"
                                />

                                <p className="break-all text-xs font-semibold text-slate-700">
                                  {source.filename || documents.find(doc => doc.document_id === source.document_id)?.filename || (message.document_id === source.document_id ? message.scope_label : source.document_id)}
                                </p>

                              </div>

                              {/* Chunk and score */}
                              <div className="mt-2 flex flex-wrap items-center justify-between gap-2">

                                <span className="text-xs text-slate-500">
                                  Source {index + 1} | Chunk {source.chunk_id}
                                </span>

                                {source.score != null &&
                                  Number.isFinite(score) && (
                                    <span className="text-xs text-slate-400">
                                      Score: {score.toFixed(2)}
                                    </span>
                                  )}

                              </div>

                              {/* Page attribution */}
                              {pageNumbers.length > 0 && (
                                <div className="mt-2 flex flex-wrap items-center gap-1.5">

                                  <span className="text-xs text-slate-500">
                                    Cited page{pageNumbers.length > 1 ? "s" : ""}:
                                  </span>

                                  {pageNumbers.map((pageNumber) => (
                                    <span
                                      key={pageNumber}
                                      className="rounded-md bg-blue-50 px-2 py-1 text-xs font-medium text-blue-700"
                                    >
                                      Page {pageNumber}
                                    </span>
                                  ))}

                                </div>
                              )}

                              {/* Supporting quotations */}
                              {supportingTexts.length > 0 && (
                                <div className="mt-3 space-y-2">

                                  {supportingTexts.map((text, textIndex) => (
                                    <blockquote
                                      key={textIndex}
                                      className="rounded-md border-l-2 border-blue-400 bg-slate-50 px-3 py-2 text-xs leading-5 text-slate-600"
                                    >
                                      "{text}"
                                    </blockquote>
                                  ))}

                                </div>
                              )}

                            </div>
                          );
                        })}

                      </div>
                    </div>
                  )}

              </div>
            </div>
          ))}

          {/* Loading */}
          {loading && (
            <div className="flex gap-3">

              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-blue-50">
                <Bot size={18} className="text-blue-600" />
              </div>

              <div className="rounded-xl bg-slate-100 px-4 py-3">
                <p className="text-sm text-slate-500">
                  KAIRO is thinking...
                </p>
              </div>

            </div>
          )}

          {/* Error */}
          {error && (
            <div className="rounded-lg border border-red-200 bg-red-50 p-3">
              <p className="text-sm text-red-700">
                {error}
              </p>
            </div>
          )}

        </div>

        {/* Chat input */}
        <div className="border-t border-slate-200 p-4">
          <label className="mb-3 flex flex-wrap items-center gap-2 text-xs font-medium text-slate-600">
            Execution mode
            <select value={executionMode} onChange={event => setExecutionMode(event.target.value)} disabled={busy} className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm">
              <option value="multi_agent">Multi-Agent Enterprise AI</option>
              <option value="standard">Standard RAG</option>
            </select>
          </label>

          <form
            onSubmit={handleSend}
            className="flex items-center gap-3"
          >

            <input
              type="text"
              value={input}
              onChange={(event) => setInput(event.target.value)}
              placeholder="Ask KAIRO..."
              disabled={loading || !scopeReady}
              className="min-w-0 flex-1 rounded-lg border border-slate-300 px-4 py-3 text-sm outline-none transition focus:border-blue-500 focus:ring-2 focus:ring-blue-100 disabled:bg-slate-50"
            />

            <button
              type="submit"
              aria-label="Send message"
              disabled={!input.trim() || loading || !scopeReady}
              className="inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-lg bg-blue-600 text-white transition hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <Send size={18} />
            </button>

          </form>

          <p className="mt-2 text-xs text-slate-400">
            Knowledge scope: {scopeLabel}
          </p>

        </div>

      </div>
        </div>
      </div>
    </div>
  );
}

export default Chat;
