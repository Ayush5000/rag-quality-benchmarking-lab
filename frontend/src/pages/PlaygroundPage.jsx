import { useEffect, useState } from 'react';
import {
  AlertCircle,
  Clock,
  FileText,
  MessageSquareCode,
  Plus,
  RotateCcw,
  Send,
  Trash2,
} from 'lucide-react';
import {
  createPlaygroundSession,
  deletePlaygroundSession,
  getDocuments,
  getPlaygroundMessages,
  getPlaygroundSessions,
  getRagSystems,
  sendPlaygroundQuery,
} from '../services/api';
import { useToast } from '../context/toastState';
import { Banner, EmptyState, PageHeader, StatusPill } from '../components/UI';
import { fmtMs } from '../utils/format';

export default function PlaygroundPage() {
  const { pushToast } = useToast();
  const [systems, setSystems] = useState([]);
  const [documents, setDocuments] = useState([]);
  const [sessions, setSessions] = useState([]);
  const [activeSession, setActiveSession] = useState(null);
  const [messages, setMessages] = useState([]);

  const [selectedSystemId, setSelectedSystemId] = useState('');
  const [selectedDoc, setSelectedDoc] = useState('');
  const [topK, setTopK] = useState(3);
  const [externalSessionId, setExternalSessionId] = useState('');
  const [query, setQuery] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    Promise.all([getRagSystems(), getDocuments(), getPlaygroundSessions()])
      .then(async ([sysRes, docRes, sessRes]) => {
        if (!active) return;
        const sysList = sysRes.systems || [];
        setSystems(sysList);
        if (sysList.length) setSelectedSystemId(String(sysList[0].id));
        setDocuments(docRes.documents || []);
        const sessList = sessRes.sessions || [];
        setSessions(sessList);
        if (sessList.length) {
          const firstSess = sessList[0];
          setActiveSession(firstSess);
          setExternalSessionId(firstSess.external_session_id || '');
          if (firstSess.rag_system_id) setSelectedSystemId(String(firstSess.rag_system_id));
          const msgData = await getPlaygroundMessages(firstSess.id);
          if (active) setMessages(msgData.messages || []);
        }
      })
      .catch((err) => active && setError(err.message));
    return () => {
      active = false;
    };
  }, []);

  async function selectSession(sess) {
    setActiveSession(sess);
    setExternalSessionId(sess.external_session_id || '');
    if (sess.rag_system_id) setSelectedSystemId(String(sess.rag_system_id));
    try {
      const data = await getPlaygroundMessages(sess.id);
      setMessages(data.messages || []);
    } catch (err) {
      pushToast(err.message, 'error');
    }
  }

  async function handleNewSession() {
    try {
      const res = await createPlaygroundSession({
        rag_system_id: selectedSystemId ? Number(selectedSystemId) : null,
        title: 'New Playground Session',
      });
      setSessions((prev) => [res.session, ...prev]);
      setActiveSession(res.session);
      setExternalSessionId(res.session.external_session_id || '');
      setMessages([]);
    } catch (err) {
      pushToast(err.message, 'error');
    }
  }

  async function handleDeleteSession(sessId, e) {
    e.stopPropagation();
    try {
      await deletePlaygroundSession(sessId);
      setSessions((prev) => prev.filter((s) => s.id !== sessId));
      if (activeSession?.id === sessId) {
        setActiveSession(null);
        setMessages([]);
      }
    } catch (err) {
      pushToast(err.message, 'error');
    }
  }

  async function submitQuestion(questionText) {
    const trimmed = questionText.trim();
    if (!trimmed) return;
    setSending(true);
    setError('');
    try {
      const res = await sendPlaygroundQuery({
        rag_system_id: selectedSystemId ? Number(selectedSystemId) : null,
        session_id: activeSession?.id || null,
        external_session_id: externalSessionId.trim() || null,
        query: trimmed,
        top_k: Number(topK),
        filename: selectedDoc || null,
      });

      setActiveSession(res.session);
      setExternalSessionId(res.session.external_session_id || '');
      setSessions((prev) => {
        const exists = prev.some((s) => s.id === res.session.id);
        return exists ? prev.map((s) => (s.id === res.session.id ? res.session : s)) : [res.session, ...prev];
      });
      setMessages((prev) => [...prev, res.user_message, res.response_message]);
      setQuery('');
      if (!res.success) {
        pushToast(res.error_message || 'RAG request failed', 'error');
      }
    } catch (err) {
      setError(err.message);
      pushToast(err.message, 'error');
    } finally {
      setSending(false);
    }
  }

  function handleFormSubmit(e) {
    e.preventDefault();
    submitQuestion(query);
  }

  function handleRetry(errIndex) {
    // Find preceding user message
    for (let i = errIndex - 1; i >= 0; i -= 1) {
      if (messages[i].role === 'user') {
        submitQuestion(messages[i].content);
        return;
      }
    }
  }

  const activeSystem = systems.find((s) => String(s.id) === String(selectedSystemId));

  return (
    <div className="page-stack">
      <PageHeader
        eyebrow="INTERACTIVE WORKBENCH"
        title="RAG Playground"
        description="Test any connected external RAG chatbot or the built-in local RAG with full conversation history, retrieved contexts, citations, and latency diagnostics."
        actions={
          <button className="btn btn-secondary" onClick={handleNewSession}>
            <Plus size={15} /> New Session
          </button>
        }
      />

      <Banner message={error} onClose={() => setError('')} />

      <div className="playground-grid">
        <aside className="card playground-sidebar">
          <div className="stack-md">
            <label className="field">
              <span>Target RAG System</span>
              <select value={selectedSystemId} onChange={(e) => setSelectedSystemId(e.target.value)}>
                {systems.map((sys) => (
                  <option key={sys.id} value={sys.id}>
                    {sys.name} ({sys.system_type === 'builtin_local' ? 'Local' : 'External API'})
                  </option>
                ))}
              </select>
            </label>

            {activeSystem?.system_type === 'builtin_local' && (
              <label className="field">
                <span>Document Scope</span>
                <select value={selectedDoc} onChange={(e) => setSelectedDoc(e.target.value)}>
                  <option value="">All uploaded documents</option>
                  {documents.map((d) => (
                    <option key={d.id} value={d.filename}>
                      {d.filename}
                    </option>
                  ))}
                </select>
              </label>
            )}

            <div className="grid-2">
              <label className="field">
                <span>Top K</span>
                <select value={topK} onChange={(e) => setTopK(e.target.value)}>
                  {[1, 2, 3, 5, 8, 10].map((k) => (
                    <option key={k} value={k}>
                      {k}
                    </option>
                  ))}
                </select>
              </label>
              <label className="field">
                <span>Session ID</span>
                <input
                  value={externalSessionId}
                  onChange={(e) => setExternalSessionId(e.target.value)}
                  placeholder="auto"
                />
              </label>
            </div>

            <div className="divider" />

            <div className="session-list-header">
              <strong>Conversation History</strong>
              <span className="muted-xs">{sessions.length}</span>
            </div>
            <div className="session-list">
              {sessions.length === 0 ? (
                <p className="muted-xs">No saved sessions yet.</p>
              ) : (
                sessions.map((s) => (
                  <div
                    key={s.id}
                    className={`session-item ${activeSession?.id === s.id ? 'active' : ''}`}
                    onClick={() => selectSession(s)}
                  >
                    <div className="session-item-title">{s.title}</div>
                    <button
                      type="button"
                      className="icon-button"
                      onClick={(e) => handleDeleteSession(s.id, e)}
                      aria-label="Delete session"
                    >
                      <Trash2 size={13} />
                    </button>
                  </div>
                ))
              )}
            </div>
          </div>
        </aside>

        <section className="card playground-main">
          <div className="playground-header">
            <div>
              <strong>{activeSystem?.name || 'Select a RAG system'}</strong>
              <span className="mono-xs muted">
                {activeSystem?.system_type === 'external_api'
                  ? activeSystem.endpoint_url
                  : 'Built-in TF-IDF + Extractive RAG'}
              </span>
            </div>
            {externalSessionId && <span className="pill pill-neutral mono-xs">session: {externalSessionId}</span>}
          </div>

          <div className="chat-thread">
            {messages.length === 0 ? (
              <EmptyState
                icon={MessageSquareCode}
                title="Send a question to test your RAG system"
                description="Responses, retrieved chunks, citations, HTTP status codes, and latency will appear here."
              />
            ) : (
              messages.map((msg, idx) => (
                <div key={msg.id || idx} className={`chat-msg chat-${msg.role}`}>
                  <div className="chat-msg-header">
                    <span className="chat-role">
                      {msg.role === 'user' ? 'You' : msg.role === 'error' ? 'API Error' : 'Chatbot Response'}
                    </span>
                    <div className="chat-meta">
                      {msg.http_status && (
                        <StatusPill status={msg.http_status < 400 ? 'healthy' : 'failed'}>
                          HTTP {msg.http_status}
                        </StatusPill>
                      )}
                      {msg.latency_ms != null && (
                        <span className="mono-xs muted">
                          <Clock size={11} /> {fmtMs(msg.latency_ms)}
                        </span>
                      )}
                      {msg.token_usage?.total_tokens != null && (
                        <span className="mono-xs muted">{msg.token_usage.total_tokens} tok</span>
                      )}
                    </div>
                  </div>

                  {msg.role === 'error' ? (
                    <div className="chat-error-box">
                      <AlertCircle size={15} />
                      <span>{msg.error_message || msg.content}</span>
                      <button
                        type="button"
                        className="btn btn-secondary btn-xs"
                        onClick={() => handleRetry(idx)}
                        disabled={sending}
                      >
                        <RotateCcw size={12} /> Retry
                      </button>
                    </div>
                  ) : (
                    <div className="chat-content">{msg.content}</div>
                  )}

                  {msg.role === 'assistant' && (() => {
                    const verifiedPages = (msg.contexts || [])
                      .map((ctx, ci) => {
                        const cite = (msg.citations || [])[ci] || {};
                        const pg = ctx.page_number ?? cite.page_number;
                        const fname = ctx.filename || cite.filename || cite.source || ctx.doc_id;
                        return { pg, fname, chunkId: ctx.chunk_id ?? cite.chunk_id };
                      })
                      .filter((x) => x.fname || x.pg != null);
                    const pdfHits = verifiedPages.filter((x) => x.pg != null);

                    return (
                      <div className="chat-artifacts">
                        {msg.citations?.length > 0 && (
                          <div className="citation-strip">
                            <span className="muted-xs">Citations:</span>
                            {msg.citations.map((c, ci) => (
                              <span key={ci} className="citation-chip">
                                <FileText size={11} /> {c.filename || c.source || JSON.stringify(c)}
                                {c.page_number != null ? ` · Page ${c.page_number}` : ''}
                                {c.chunk_id != null ? ` · #${c.chunk_id}` : ''}
                              </span>
                            ))}
                          </div>
                        )}

                        {(pdfHits.length > 0 || (msg.contexts?.length || 0) > 0) && (
                          <div className="info-banner" style={{ marginTop: 6 }}>
                            <FileText size={14} />
                            <span>
                              {pdfHits.length > 0 ? (
                                <>
                                  <strong>Doubt this answer? Check &amp; match in PDF:</strong>{' '}
                                  {pdfHits
                                    .map(
                                      (h) =>
                                        `Page ${h.pg} of ${h.fname || 'document'}${h.chunkId != null ? ` (Chunk #${h.chunkId})` : ''}`
                                    )
                                    .join(' · ')}
                                </>
                              ) : (
                                <>
                                  <strong>Check &amp; match source:</strong> Expand Retrieved Contexts below to verify the exact source snippet(s) word-for-word.
                                </>
                              )}
                            </span>
                          </div>
                        )}

                        {msg.contexts?.length > 0 && (
                          <details className="inline-details">
                            <summary>Retrieved Contexts ({msg.contexts.length})</summary>
                            <div className="context-list">
                              {msg.contexts.map((ctx, ci) => (
                                <div key={ci} className="context-card">
                                  <div className="context-card-head">
                                    <span>
                                      {ctx.filename || ctx.doc_id || `Context ${ci + 1}`}
                                      {ctx.page_number != null ? ` · Page ${ctx.page_number}` : ''}
                                      {ctx.chunk_id != null ? ` · Chunk ${ctx.chunk_id}` : ''}
                                    </span>
                                    {ctx.relevance_score != null && (
                                      <span className="mono-xs">{(Number(ctx.relevance_score) * 100).toFixed(1)}%</span>
                                    )}
                                  </div>
                                  <p>{ctx.text}</p>
                                </div>
                              ))}
                            </div>
                          </details>
                        )}

                        {msg.raw_response_preview && (
                          <details className="inline-details">
                            <summary>Raw Response Preview</summary>
                            <pre className="raw-pre">{msg.raw_response_preview}</pre>
                          </details>
                        )}
                      </div>
                    );
                  })()}
                </div>
              ))
            )}
          </div>

          <form className="chat-composer" onSubmit={handleFormSubmit}>
            <textarea
              rows={2}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Ask a question to your connected RAG system…"
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault();
                  submitQuestion(query);
                }
              }}
              disabled={sending}
            />
            <button type="submit" className="btn btn-primary" disabled={sending || !query.trim()}>
              <Send size={15} /> {sending ? 'Sending…' : 'Send'}
            </button>
          </form>
        </section>
      </div>
    </div>
  );
}
