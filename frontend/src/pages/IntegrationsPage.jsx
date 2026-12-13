import { useEffect, useState } from 'react';
import {
  CheckCircle2,
  Edit3,
  Globe,
  KeyRound,
  Play,
  Plus,
  Server,
  ShieldCheck,
  Trash2,
  X,
} from 'lucide-react';
import {
  createRagSystem,
  deleteRagSystem,
  getRagSystems,
  testDraftRagSystem,
  testRagSystem,
  updateRagSystem,
} from '../services/api';
import { useToast } from '../context/toastState';
import {
  Banner,
  ConfirmModal,
  EmptyState,
  PageHeader,
  SkeletonRows,
  StatusPill,
} from '../components/UI';
import { fmtDate, fmtMs } from '../utils/format';

const DEFAULT_FORM = {
  name: '',
  description: '',
  system_type: 'external_api',
  retrieval_technique: 'tfidf_cosine',
  endpoint_url: '',
  http_method: 'POST',
  auth_type: 'none',
  auth_header_name: 'X-API-Key',
  api_key: '',
  headers_text: '{}',
  request_template_text: JSON.stringify({ query: '{{query}}', session_id: '{{session_id}}', top_k: '{{top_k}}' }, null, 2),
  query_param_name: '',
  query_field: 'query',
  answer_field: 'answer',
  contexts_field: 'contexts',
  context_text_field: '',
  sources_field: 'sources',
  session_id_field: 'session_id',
  token_usage_field: 'usage',
  cost_field: '',
  timeout_seconds: 30,
  top_k_default: 3,
  input_cost_per_1k: '',
  output_cost_per_1k: '',
};

const PRESETS = [
  {
    label: 'Standard RAG API',
    patch: {
      http_method: 'POST',
      request_template_text: JSON.stringify({ query: '{{query}}', session_id: '{{session_id}}', top_k: '{{top_k}}' }, null, 2),
      answer_field: 'answer',
      contexts_field: 'contexts',
      context_text_field: '',
      sources_field: 'sources',
      session_id_field: 'session_id',
      token_usage_field: 'usage',
    },
  },
  {
    label: 'OpenAI Chat Schema',
    patch: {
      http_method: 'POST',
      auth_type: 'bearer',
      request_template_text: JSON.stringify(
        { model: 'gpt-4o-mini', messages: [{ role: 'user', content: '{{query}}' }] },
        null,
        2
      ),
      answer_field: 'choices[0].message.content',
      contexts_field: 'contexts',
      context_text_field: '',
      sources_field: 'citations',
      session_id_field: '',
      token_usage_field: 'usage',
    },
  },
  {
    label: 'ShopEase OpenAI GPT RAG (/openai-rag/chat)',
    patch: {
      name: 'ShopEase External — OpenAI GPT + MMR',
      description: 'MMR retrieval + OpenAI GPT-4o-mini generation (differs from local extractive bots by using an LLM).',
      endpoint_url: 'http://127.0.0.1:8001/openai-rag/chat',
      http_method: 'POST',
      auth_type: 'bearer',
      request_template_text: JSON.stringify({ query: '{{query}}', session_id: '{{session_id}}', top_k: '{{top_k}}' }, null, 2),
      answer_field: 'answer',
      contexts_field: 'contexts',
      context_text_field: '',
      sources_field: 'sources',
      session_id_field: 'session_id',
      token_usage_field: 'usage',
    },
  },
];

const TECHNIQUE_LABELS = {
  tfidf_cosine: 'TF-IDF Cosine',
  bm25_okapi: 'Okapi BM25',
  hybrid_rerank: 'Hybrid Word+Char+Jaccard',
  mmr_diverse: 'MMR Diverse',
};

export default function IntegrationsPage() {
  const { pushToast } = useToast();
  const [systems, setSystems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(DEFAULT_FORM);
  const [saving, setSaving] = useState(false);
  const [testingId, setTestingId] = useState(null);
  const [testResult, setTestResult] = useState(null);
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [deleting, setDeleting] = useState(false);

  async function load() {
    setLoading(true);
    setError('');
    try {
      const data = await getRagSystems();
      setSystems(data.systems || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    let active = true;
    getRagSystems()
      .then((data) => active && setSystems(data.systems || []))
      .catch((err) => active && setError(err.message))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, []);

  function openCreate() {
    setEditing(null);
    setForm(DEFAULT_FORM);
    setTestResult(null);
    setModalOpen(true);
  }

  function openEdit(sys) {
    setEditing(sys);
    setTestResult(null);
    setForm({
      name: sys.name || '',
      description: sys.description || '',
      system_type: sys.system_type || 'external_api',
      retrieval_technique: sys.retrieval_technique || 'tfidf_cosine',
      endpoint_url: sys.endpoint_url || '',
      http_method: sys.http_method || 'POST',
      auth_type: sys.auth_type || 'none',
      auth_header_name: sys.auth_header_name || 'X-API-Key',
      api_key: '',
      headers_text: JSON.stringify(sys.headers || {}, null, 2),
      request_template_text: sys.request_template
        ? JSON.stringify(sys.request_template, null, 2)
        : '',
      query_param_name: sys.query_param_name || '',
      query_field: sys.query_field || 'query',
      answer_field: sys.answer_field || 'answer',
      contexts_field: sys.contexts_field || '',
      context_text_field: sys.context_text_field || '',
      sources_field: sys.sources_field || '',
      session_id_field: sys.session_id_field || '',
      token_usage_field: sys.token_usage_field || '',
      cost_field: sys.cost_field || '',
      timeout_seconds: sys.timeout_seconds ?? 30,
      top_k_default: sys.top_k_default ?? 3,
      input_cost_per_1k: sys.input_cost_per_1k ?? '',
      output_cost_per_1k: sys.output_cost_per_1k ?? '',
    });
    setModalOpen(true);
  }

  function buildPayload() {
    let parsedHeaders = {};
    if (form.headers_text.trim()) {
      try {
        parsedHeaders = JSON.parse(form.headers_text);
      } catch {
        throw new Error('Custom headers must be valid JSON.');
      }
    }
    let parsedTemplate = null;
    if (form.request_template_text.trim()) {
      try {
        parsedTemplate = JSON.parse(form.request_template_text);
      } catch {
        throw new Error('Request JSON template must be valid JSON.');
      }
    }
    return {
      name: form.name.trim(),
      description: form.description.trim() || null,
      system_type: form.system_type,
      retrieval_technique: form.retrieval_technique || 'tfidf_cosine',
      endpoint_url: form.system_type === 'external_api' ? form.endpoint_url.trim() : null,
      http_method: form.system_type === 'external_api' ? form.http_method : 'LOCAL',
      auth_type: form.auth_type,
      auth_header_name: form.auth_header_name.trim() || null,
      api_key: form.api_key.trim() || null,
      headers: parsedHeaders,
      request_template: parsedTemplate,
      query_param_name: form.query_param_name.trim() || null,
      query_field: form.query_field.trim() || 'query',
      answer_field: form.answer_field.trim() || 'answer',
      contexts_field: form.contexts_field.trim() || null,
      context_text_field: form.context_text_field.trim() || null,
      sources_field: form.sources_field.trim() || null,
      session_id_field: form.session_id_field.trim() || null,
      token_usage_field: form.token_usage_field.trim() || null,
      cost_field: form.cost_field.trim() || null,
      timeout_seconds: Number(form.timeout_seconds) || 30,
      top_k_default: Number(form.top_k_default) || 3,
      input_cost_per_1k: form.input_cost_per_1k === '' ? null : Number(form.input_cost_per_1k),
      output_cost_per_1k: form.output_cost_per_1k === '' ? null : Number(form.output_cost_per_1k),
    };
  }

  async function handleSave(e) {
    e.preventDefault();
    setSaving(true);
    setError('');
    try {
      const payload = buildPayload();
      if (editing) {
        await updateRagSystem(editing.id, payload);
        pushToast(`Updated "${payload.name}"`, 'success');
      } else {
        await createRagSystem(payload);
        pushToast(`Connected "${payload.name}"`, 'success');
      }
      setModalOpen(false);
      await load();
    } catch (err) {
      setError(err.message);
      pushToast(err.message, 'error');
    } finally {
      setSaving(false);
    }
  }

  async function handleTestDraft() {
    setTestingId('draft');
    setTestResult(null);
    setError('');
    try {
      const payload = buildPayload();
      const res = await testDraftRagSystem(payload);
      setTestResult(res);
      pushToast(res.ok ? `Connection succeeded (${res.latency_ms} ms)` : res.error_message, res.ok ? 'success' : 'error');
    } catch (err) {
      setError(err.message);
      pushToast(err.message, 'error');
    } finally {
      setTestingId(null);
    }
  }

  async function handleTestSaved(sys) {
    setTestingId(sys.id);
    setTestResult(null);
    try {
      const res = await testRagSystem(sys.id);
      setTestResult({ ...res, systemName: sys.name });
      pushToast(
        res.ok ? `${sys.name} responded in ${res.latency_ms} ms` : `${sys.name}: ${res.error_message}`,
        res.ok ? 'success' : 'error'
      );
      await load();
    } catch (err) {
      pushToast(err.message, 'error');
    } finally {
      setTestingId(null);
    }
  }

  async function handleDelete() {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      await deleteRagSystem(deleteTarget.id);
      pushToast(`Deleted "${deleteTarget.name}"`, 'success');
      setDeleteTarget(null);
      await load();
    } catch (err) {
      pushToast(err.message, 'error');
    } finally {
      setDeleting(false);
    }
  }

  return (
    <div className="page-stack">
      <PageHeader
        eyebrow="SYSTEM CONNECTOR"
        title="RAG Systems & Integrations"
        description="Use all 4 built-in similarity techniques locally or connect any external LLM/RAG API with configurable headers, auth, JSON templates, and response mappings."
        actions={
          <button className="btn btn-primary" onClick={openCreate}>
            <Plus size={15} /> Add External RAG
          </button>
        }
      />

      <Banner message={error} onClose={() => setError('')} />

      <div className="info-banner">
        <ShieldCheck size={16} />
        <span>
          API keys & Bearer tokens are encrypted at rest (Fernet) and never returned to the browser. External requests enforce SSRF protection (blocking private IPs, metadata endpoints, and unsafe redirects).
        </span>
      </div>

      {testResult && !modalOpen && (
        <section className="card">
          <div className="card-header">
            <div>
              <h2>Connection Test Result {testResult.systemName ? `— ${testResult.systemName}` : ''}</h2>
              <p>
                HTTP {testResult.http_status ?? 'N/A'} · {fmtMs(testResult.latency_ms)}
              </p>
            </div>
            <div className="btn-row">
              <StatusPill status={testResult.ok ? 'healthy' : 'failed'}>
                {testResult.ok ? 'Connected' : testResult.error_type || 'Failed'}
              </StatusPill>
              <button className="icon-button" onClick={() => setTestResult(null)} aria-label="Close test result">
                <X size={16} />
              </button>
            </div>
          </div>
          {testResult.error_message ? (
            <Banner type="error" message={testResult.error_message} />
          ) : (
            <div className="stack-sm">
              <div className="code-box">
                <span className="code-label">Extracted Answer</span>
                <p>{testResult.extracted_answer}</p>
              </div>
              <div className="grid-2">
                <div className="code-box">
                  <span className="code-label">Extracted Contexts ({testResult.extracted_contexts?.length || 0})</span>
                  <pre>{JSON.stringify(testResult.extracted_contexts || [], null, 2)}</pre>
                </div>
                <div className="code-box">
                  <span className="code-label">Extracted Sources ({testResult.extracted_sources?.length || 0})</span>
                  <pre>{JSON.stringify(testResult.extracted_sources || [], null, 2)}</pre>
                </div>
              </div>
            </div>
          )}
        </section>
      )}

      {loading ? (
        <section className="card">
          <SkeletonRows count={4} />
        </section>
      ) : systems.length === 0 ? (
        <section className="card">
          <EmptyState
            icon={Server}
            title="No RAG systems found"
            description="Add an external RAG endpoint to test and benchmark."
            action={
              <button className="btn btn-primary" onClick={openCreate}>
                <Plus size={15} /> Add External RAG
              </button>
            }
          />
        </section>
      ) : (
        <div className="cards-grid">
          {systems.map((sys) => (
            <article key={sys.id} className="card system-card">
              <div className="system-card-top">
                <div className="system-title-row">
                  <div className={`system-badge ${sys.system_type}`}>
                    {sys.system_type === 'builtin_local' ? <Server size={16} /> : <Globe size={16} />}
                  </div>
                  <div>
                    <h3>{sys.name}</h3>
                    <span className="mono-xs muted">
                      {sys.system_type === 'builtin_local'
                        ? `Built-in Local Pipeline · ${TECHNIQUE_LABELS[sys.retrieval_technique] || sys.retrieval_technique || 'TF-IDF Cosine'}`
                        : sys.endpoint_url}
                    </span>
                  </div>
                </div>
                <StatusPill status={sys.last_test_status || 'untested'}>
                  {sys.last_test_status || 'untested'}
                </StatusPill>
              </div>

              {sys.description && <p className="system-desc">{sys.description}</p>}

              <div className="system-meta-grid">
                <div>
                  <span>Method / Auth</span>
                  <strong className="mono-xs">
                    {sys.http_method} · {sys.auth_type}
                    {sys.has_credentials ? ` (${sys.masked_credential})` : ''}
                  </strong>
                </div>
                <div>
                  <span>Answer Field</span>
                  <strong className="mono-xs">{sys.answer_field}</strong>
                </div>
                <div>
                  <span>Contexts Field</span>
                  <strong className="mono-xs">{sys.contexts_field || 'Not exposed'}</strong>
                </div>
                <div>
                  <span>Last Latency</span>
                  <strong className="mono-xs">{fmtMs(sys.last_test_latency_ms)}</strong>
                </div>
              </div>

              {sys.last_test_error && (
                <div className="inline-err mono-xs">{sys.last_test_error}</div>
              )}

              <div className="system-card-footer">
                <span className="muted-xs">
                  {sys.last_tested_at ? `Tested ${fmtDate(sys.last_tested_at)}` : 'Never tested'}
                </span>
                <div className="btn-row">
                  <button
                    className="btn btn-secondary btn-sm"
                    onClick={() => handleTestSaved(sys)}
                    disabled={testingId === sys.id}
                  >
                    <Play size={13} /> {testingId === sys.id ? 'Testing…' : 'Test'}
                  </button>
                  <button className="btn btn-secondary btn-sm" onClick={() => openEdit(sys)}>
                    <Edit3 size={13} /> Edit
                  </button>
                  {sys.system_type !== 'builtin_local' && (
                    <button
                      className="icon-button danger-hover"
                      onClick={() => setDeleteTarget(sys)}
                      aria-label={`Delete ${sys.name}`}
                    >
                      <Trash2 size={15} />
                    </button>
                  )}
                </div>
              </div>
            </article>
          ))}
        </div>
      )}

      {modalOpen && (
        <div
          className="modal-backdrop"
          role="presentation"
          onMouseDown={(e) => e.target === e.currentTarget && !saving && setModalOpen(false)}
        >
          <section className="modal-card modal-lg" role="dialog" aria-modal="true">
            <div className="modal-header">
              <div>
                <h2>{editing ? `Configure ${editing.name}` : 'Connect External RAG Chatbot'}</h2>
                <p>Map request payload, authentication, and JSON response paths.</p>
              </div>
              <button className="icon-button" onClick={() => setModalOpen(false)} aria-label="Close">
                <X size={18} />
              </button>
            </div>

            {editing?.system_type !== 'builtin_local' && (
              <div className="preset-bar">
                <span className="muted-xs">Load schema preset:</span>
                {PRESETS.map((p) => (
                  <button
                    key={p.label}
                    type="button"
                    className="btn btn-ghost btn-xs"
                    onClick={() => setForm((prev) => ({ ...prev, ...p.patch }))}
                  >
                    {p.label}
                  </button>
                ))}
              </div>
            )}

            <form className="modal-body form-grid" onSubmit={handleSave}>
              <div className="form-section-title">General</div>
              <div className="grid-2">
                <label className="field">
                  <span>System Name *</span>
                  <input
                    required
                    value={form.name}
                    onChange={(e) => setForm({ ...form, name: e.target.value })}
                    placeholder="e.g. Support Bot v2 (Staging)"
                  />
                </label>
                <label className="field">
                  <span>Description</span>
                  <input
                    value={form.description}
                    onChange={(e) => setForm({ ...form, description: e.target.value })}
                    placeholder="Model / retriever details"
                  />
                </label>
              </div>

              {form.system_type === 'builtin_local' && (
                <label className="field">
                  <span>Local Retrieval Technique</span>
                  <select
                    value={form.retrieval_technique}
                    onChange={(e) => setForm({ ...form, retrieval_technique: e.target.value })}
                  >
                    <option value="tfidf_cosine">TF-IDF Cosine Similarity</option>
                    <option value="bm25_okapi">Okapi BM25</option>
                    <option value="hybrid_rerank">Hybrid Word + Char N-gram + Jaccard</option>
                    <option value="mmr_diverse">MMR (Maximal Marginal Relevance)</option>
                  </select>
                </label>
              )}

              {form.system_type !== 'builtin_local' && (
                <>
                  <div className="form-section-title">Endpoint & Authentication</div>
                  <div className="grid-3-1">
                    <label className="field">
                      <span>REST Endpoint URL *</span>
                      <input
                        required
                        value={form.endpoint_url}
                        onChange={(e) => setForm({ ...form, endpoint_url: e.target.value })}
                        placeholder="https://api.yourdomain.com/v1/rag/chat"
                      />
                    </label>
                    <label className="field">
                      <span>Method</span>
                      <select
                        value={form.http_method}
                        onChange={(e) => setForm({ ...form, http_method: e.target.value })}
                      >
                        <option value="POST">POST</option>
                        <option value="GET">GET</option>
                      </select>
                    </label>
                  </div>

                  <div className="grid-3">
                    <label className="field">
                      <span>Auth Type</span>
                      <select
                        value={form.auth_type}
                        onChange={(e) => setForm({ ...form, auth_type: e.target.value })}
                      >
                        <option value="none">None</option>
                        <option value="bearer">Bearer Token</option>
                        <option value="api_key_header">API Key Header</option>
                        <option value="custom_header">Custom Header</option>
                      </select>
                    </label>
                    <label className="field">
                      <span>Auth Header Name</span>
                      <input
                        disabled={form.auth_type === 'none' || form.auth_type === 'bearer'}
                        value={form.auth_type === 'bearer' ? 'Authorization' : form.auth_header_name}
                        onChange={(e) => setForm({ ...form, auth_header_name: e.target.value })}
                        placeholder="X-API-Key"
                      />
                    </label>
                    <label className="field">
                      <span>
                        <KeyRound size={12} /> Token / API Key{' '}
                        {editing?.has_credentials && <em className="muted-xs">(saved; leave blank to keep)</em>}
                      </span>
                      <input
                        type="password"
                        disabled={form.auth_type === 'none'}
                        value={form.api_key}
                        onChange={(e) => setForm({ ...form, api_key: e.target.value })}
                        placeholder={editing?.has_credentials ? editing.masked_credential : 'Paste secret'}
                      />
                    </label>
                  </div>

                  <div className="form-section-title">Basic Response Mapping</div>
                  <div className="grid-3">
                    <label className="field">
                      <span>Answer Field Path *</span>
                      <input
                        required
                        value={form.answer_field}
                        onChange={(e) => setForm({ ...form, answer_field: e.target.value })}
                        placeholder="answer or data.reply"
                      />
                    </label>
                    <label className="field">
                      <span>Contexts Field Path</span>
                      <input
                        value={form.contexts_field}
                        onChange={(e) => setForm({ ...form, contexts_field: e.target.value })}
                        placeholder="contexts (blank if unavailable)"
                      />
                    </label>
                    <label className="field">
                      <span>Sources / Citations Path</span>
                      <input
                        value={form.sources_field}
                        onChange={(e) => setForm({ ...form, sources_field: e.target.value })}
                        placeholder="sources"
                      />
                    </label>
                  </div>

                  <details className="advanced-mapping">
                    <summary>Advanced Request &amp; Response Mapping (JSON templates, headers, nested fields)</summary>
                    <div className="form-grid" style={{ marginTop: 12 }}>
                      <div className="grid-2">
                        <label className="field">
                          <span>Request JSON Template (placeholders: {'{{query}}'}, {'{{session_id}}'}, {'{{top_k}}'})</span>
                          <textarea
                            rows={4}
                            className="mono-input"
                            value={form.request_template_text}
                            onChange={(e) => setForm({ ...form, request_template_text: e.target.value })}
                          />
                        </label>
                        <label className="field">
                          <span>Custom Request Headers (JSON)</span>
                          <textarea
                            rows={4}
                            className="mono-input"
                            value={form.headers_text}
                            onChange={(e) => setForm({ ...form, headers_text: e.target.value })}
                          />
                        </label>
                      </div>

                      <div className="grid-3">
                        <label className="field">
                          <span>URL Query Param (optional)</span>
                          <input
                            value={form.query_param_name}
                            onChange={(e) => setForm({ ...form, query_param_name: e.target.value })}
                            placeholder="e.g. q"
                          />
                        </label>
                        <label className="field">
                          <span>Fallback Query Field</span>
                          <input
                            value={form.query_field}
                            onChange={(e) => setForm({ ...form, query_field: e.target.value })}
                            placeholder="query"
                          />
                        </label>
                        <label className="field">
                          <span>Timeout (seconds)</span>
                          <input
                            type="number"
                            min={1}
                            max={120}
                            value={form.timeout_seconds}
                            onChange={(e) => setForm({ ...form, timeout_seconds: e.target.value })}
                          />
                        </label>
                      </div>

                      <div className="grid-3">
                        <label className="field">
                          <span>Context Object Text Sub-field</span>
                          <input
                            value={form.context_text_field}
                            onChange={(e) => setForm({ ...form, context_text_field: e.target.value })}
                            placeholder="text or content (if objects)"
                          />
                        </label>
                        <label className="field">
                          <span>Session ID Path</span>
                          <input
                            value={form.session_id_field}
                            onChange={(e) => setForm({ ...form, session_id_field: e.target.value })}
                            placeholder="session_id"
                          />
                        </label>
                        <label className="field">
                          <span>Token Usage Path</span>
                          <input
                            value={form.token_usage_field}
                            onChange={(e) => setForm({ ...form, token_usage_field: e.target.value })}
                            placeholder="usage"
                          />
                        </label>
                      </div>
                    </div>
                  </details>
                </>
              )}

              <div className="grid-3">
                <label className="field">
                  <span>Default Top-K</span>
                  <input
                    type="number"
                    min={1}
                    max={20}
                    value={form.top_k_default}
                    onChange={(e) => setForm({ ...form, top_k_default: e.target.value })}
                  />
                </label>
                <label className="field">
                  <span>Input Cost / 1k tokens ($)</span>
                  <input
                    type="number"
                    step="0.0001"
                    min={0}
                    value={form.input_cost_per_1k}
                    onChange={(e) => setForm({ ...form, input_cost_per_1k: e.target.value })}
                    placeholder="Optional"
                  />
                </label>
                <label className="field">
                  <span>Output Cost / 1k tokens ($)</span>
                  <input
                    type="number"
                    step="0.0001"
                    min={0}
                    value={form.output_cost_per_1k}
                    onChange={(e) => setForm({ ...form, output_cost_per_1k: e.target.value })}
                    placeholder="Optional"
                  />
                </label>
              </div>

              {testResult && (
                <div className={`banner ${testResult.ok ? 'banner-success' : 'banner-error'}`}>
                  <span>
                    {testResult.ok ? (
                      <>
                        <CheckCircle2 size={15} /> Test passed ({testResult.latency_ms} ms): &ldquo;
                        {testResult.extracted_answer?.slice(0, 140)}&rdquo;
                      </>
                    ) : (
                      testResult.error_message
                    )}
                  </span>
                </div>
              )}

              <div className="modal-footer">
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={handleTestDraft}
                  disabled={testingId === 'draft' || saving}
                >
                  <Play size={14} /> {testingId === 'draft' ? 'Testing…' : 'Test Connection'}
                </button>
                <button type="button" className="btn btn-ghost" onClick={() => setModalOpen(false)} disabled={saving}>
                  Cancel
                </button>
                <button type="submit" className="btn btn-primary" disabled={saving}>
                  {saving ? 'Saving…' : editing ? 'Save Changes' : 'Create Integration'}
                </button>
              </div>
            </form>
          </section>
        </div>
      )}

      <ConfirmModal
        open={Boolean(deleteTarget)}
        title="Delete RAG System?"
        description={`Remove "${deleteTarget?.name}" and its encrypted integration credentials? Existing benchmark history snapshots will be preserved.`}
        confirmLabel="Delete System"
        busy={deleting}
        onCancel={() => setDeleteTarget(null)}
        onConfirm={handleDelete}
      />
    </div>
  );
}
