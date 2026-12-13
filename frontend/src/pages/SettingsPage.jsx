import { useEffect, useState } from 'react';
import { CheckCircle2, Database, KeyRound, Mail, Play, Save, ShieldCheck } from 'lucide-react';
import {
  getDatabaseSummary,
  getMethodology,
  getSecurityStatus,
  getSettings,
  testEmailAlert,
  testLlmJudge,
  updateSettings,
} from '../services/api';
import { useToast } from '../context/toastState';
import { Banner, PageHeader, SkeletonRows, StatusPill } from '../components/UI';

export default function SettingsPage() {
  const { pushToast } = useToast();
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [testingJudge, setTestingJudge] = useState(false);
  const [testingEmail, setTestingEmail] = useState(false);
  const [error, setError] = useState('');
  const [security, setSecurity] = useState(null);
  const [methodology, setMethodology] = useState(null);
  const [dbSummary, setDbSummary] = useState(null);

  const [form, setForm] = useState({
    username: '',
    llm_judge_enabled: false,
    llm_judge_base_url: 'https://api.openai.com/v1',
    llm_judge_model: 'gpt-4o-mini',
    llm_judge_api_key: '',
    has_llm_judge_api_key: false,
    masked_llm_judge_api_key: '',
    input_cost_per_1k: '',
    output_cost_per_1k: '',
    correctness_threshold: 0.6,
    faithfulness_threshold: 0.55,
    relevance_threshold: 0.45,
    smtp_enabled: false,
    smtp_host: 'smtp.gmail.com',
    smtp_port: 587,
    smtp_user: '',
    smtp_from: '',
    smtp_password: '',
    has_smtp_password: false,
    masked_smtp_password: '',
  });

  useEffect(() => {
    Promise.all([getSettings(), getSecurityStatus(), getMethodology(), getDatabaseSummary()])
      .then(([s, sec, meth, db]) => {
        setForm((prev) => ({
          ...prev,
          username: s.username || '',
          llm_judge_enabled: Boolean(s.llm_judge_enabled),
          llm_judge_base_url: s.llm_judge_base_url || 'https://api.openai.com/v1',
          llm_judge_model: s.llm_judge_model || 'gpt-4o-mini',
          has_llm_judge_api_key: s.has_llm_judge_api_key,
          masked_llm_judge_api_key: s.masked_llm_judge_api_key || '',
          input_cost_per_1k: s.input_cost_per_1k ?? '',
          output_cost_per_1k: s.output_cost_per_1k ?? '',
          correctness_threshold: s.correctness_threshold ?? 0.6,
          faithfulness_threshold: s.faithfulness_threshold ?? 0.55,
          relevance_threshold: s.relevance_threshold ?? 0.45,
          smtp_enabled: Boolean(s.smtp_enabled),
          smtp_host: s.smtp_host || 'smtp.gmail.com',
          smtp_port: s.smtp_port || 587,
          smtp_user: s.smtp_user || '',
          smtp_from: s.smtp_from || '',
          has_smtp_password: Boolean(s.has_smtp_password),
          masked_smtp_password: s.masked_smtp_password || '',
        }));
        setSecurity(sec);
        setMethodology(meth);
        setDbSummary(db);
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  function buildPayload(extra = {}) {
    return {
      username: form.username.trim() || null,
      llm_judge_enabled: form.llm_judge_enabled,
      llm_judge_base_url: form.llm_judge_base_url || null,
      llm_judge_model: form.llm_judge_model || null,
      llm_judge_api_key: form.llm_judge_api_key || null,
      input_cost_per_1k: form.input_cost_per_1k === '' ? null : Number(form.input_cost_per_1k),
      output_cost_per_1k: form.output_cost_per_1k === '' ? null : Number(form.output_cost_per_1k),
      correctness_threshold: Number(form.correctness_threshold),
      faithfulness_threshold: Number(form.faithfulness_threshold),
      relevance_threshold: Number(form.relevance_threshold),
      smtp_enabled: form.smtp_enabled,
      smtp_host: form.smtp_host || null,
      smtp_port: Number(form.smtp_port) || 587,
      smtp_user: form.smtp_user || null,
      smtp_from: form.smtp_from || null,
      smtp_password: form.smtp_password || null,
      ...extra,
    };
  }

  async function handleSave(e) {
    e.preventDefault();
    setSaving(true);
    setError('');
    try {
      const updated = await updateSettings(buildPayload());
      setForm((prev) => ({
        ...prev,
        llm_judge_api_key: '',
        has_llm_judge_api_key: updated.has_llm_judge_api_key,
        masked_llm_judge_api_key: updated.masked_llm_judge_api_key || '',
        smtp_password: '',
        has_smtp_password: updated.has_smtp_password,
        masked_smtp_password: updated.masked_smtp_password || '',
      }));
      pushToast('Settings saved securely', 'success');
    } catch (err) {
      setError(err.message);
      pushToast(err.message, 'error');
    } finally {
      setSaving(false);
    }
  }

  async function handleClearKey() {
    try {
      const updated = await updateSettings(buildPayload({ llm_judge_api_key: null, clear_llm_judge_api_key: true }));
      setForm((prev) => ({
        ...prev,
        llm_judge_api_key: '',
        has_llm_judge_api_key: updated.has_llm_judge_api_key,
        masked_llm_judge_api_key: '',
      }));
      pushToast('LLM judge API key cleared', 'info');
    } catch (err) {
      pushToast(err.message, 'error');
    }
  }

  async function handleTestJudge() {
    setTestingJudge(true);
    try {
      const res = await testLlmJudge();
      if (res.available) {
        pushToast(`LLM Judge responded (${res.model}): correctness ${(res.correctness * 100).toFixed(0)}%`, 'success');
      } else {
        pushToast(res.reason || 'LLM Judge unavailable', 'error');
      }
    } catch (err) {
      pushToast(err.message, 'error');
    } finally {
      setTestingJudge(false);
    }
  }

  async function handleTestEmail() {
    setTestingEmail(true);
    try {
      const res = await testEmailAlert();
      pushToast(res.email_status, res.email_sent ? 'success' : 'error', 6000);
    } catch (err) {
      pushToast(err.message, 'error');
    } finally {
      setTestingEmail(false);
    }
  }

  return (
    <div className="page-stack">
      <PageHeader
        eyebrow="WORKSPACE CONFIGURATION"
        title="Settings, Email Alerts & SQL Database"
        description="Configure failure thresholds, optional OpenAI LLM Judge, SMTP login email notifications, and inspect stored SQL database tables."
      />

      <Banner message={error} onClose={() => setError('')} />

      {loading ? (
        <section className="card">
          <SkeletonRows count={5} />
        </section>
      ) : (
        <>
          <form className="grid-2" onSubmit={handleSave}>
            <section className="card stack-md">
              <div className="card-header">
                <div>
                  <h2>Profile &amp; Failure Thresholds</h2>
                  <p>Controls when questions are automatically flagged in Failure Analysis</p>
                </div>
              </div>

              <label className="field">
                <span>Username</span>
                <input
                  value={form.username}
                  onChange={(e) => setForm({ ...form, username: e.target.value })}
                  pattern="[A-Za-z0-9_.\-]+"
                  minLength={3}
                  maxLength={60}
                  placeholder="your_username"
                />
              </label>

              <div className="grid-3">
                <label className="field">
                  <span>Correctness Threshold</span>
                  <input
                    type="number"
                    step="0.05"
                    min={0}
                    max={1}
                    value={form.correctness_threshold}
                    onChange={(e) => setForm({ ...form, correctness_threshold: e.target.value })}
                  />
                </label>
                <label className="field">
                  <span>Faithfulness Threshold</span>
                  <input
                    type="number"
                    step="0.05"
                    min={0}
                    max={1}
                    value={form.faithfulness_threshold}
                    onChange={(e) => setForm({ ...form, faithfulness_threshold: e.target.value })}
                  />
                </label>
                <label className="field">
                  <span>Relevance Threshold</span>
                  <input
                    type="number"
                    step="0.05"
                    min={0}
                    max={1}
                    value={form.relevance_threshold}
                    onChange={(e) => setForm({ ...form, relevance_threshold: e.target.value })}
                  />
                </label>
              </div>

              <div className="grid-2">
                <label className="field">
                  <span>Default Input Cost / 1k Tokens ($)</span>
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
                  <span>Default Output Cost / 1k Tokens ($)</span>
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

              <div>
                <button type="submit" className="btn btn-primary" disabled={saving}>
                  <Save size={15} /> {saving ? 'Saving…' : 'Save Settings'}
                </button>
              </div>
            </section>

            <section className="card stack-md">
              <div className="card-header">
                <div>
                  <h2>Optional OpenAI-Compatible LLM Judge</h2>
                  <p>Local deterministic &amp; heuristic metrics run free without any API key</p>
                </div>
              </div>

              <label className="checkbox-field">
                <input
                  type="checkbox"
                  checked={form.llm_judge_enabled}
                  onChange={(e) => setForm({ ...form, llm_judge_enabled: e.target.checked })}
                />
                <span>Enable LLM-as-a-Judge scoring during benchmarks</span>
              </label>

              <label className="field">
                <span>OpenAI-Compatible Base URL</span>
                <input
                  value={form.llm_judge_base_url}
                  onChange={(e) => setForm({ ...form, llm_judge_base_url: e.target.value })}
                  placeholder="https://api.openai.com/v1"
                />
              </label>

              <label className="field">
                <span>Judge Model Name</span>
                <input
                  value={form.llm_judge_model}
                  onChange={(e) => setForm({ ...form, llm_judge_model: e.target.value })}
                  placeholder="gpt-4o-mini"
                />
              </label>

              <label className="field">
                <span>
                  <KeyRound size={12} /> API Key{' '}
                  {form.has_llm_judge_api_key && (
                    <em className="muted-xs">(stored encrypted: {form.masked_llm_judge_api_key})</em>
                  )}
                </span>
                <input
                  type="password"
                  value={form.llm_judge_api_key}
                  onChange={(e) => setForm({ ...form, llm_judge_api_key: e.target.value })}
                  placeholder={form.has_llm_judge_api_key ? 'Leave blank to keep existing key' : 'sk-...'}
                />
              </label>

              <div className="btn-row">
                <button type="submit" className="btn btn-primary" disabled={saving}>
                  <Save size={14} /> Save Judge Config
                </button>
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={handleTestJudge}
                  disabled={testingJudge || !form.has_llm_judge_api_key}
                >
                  <Play size={14} /> {testingJudge ? 'Testing…' : 'Test Judge'}
                </button>
                {form.has_llm_judge_api_key && (
                  <button type="button" className="btn btn-ghost" onClick={handleClearKey}>
                    Clear Key
                  </button>
                )}
              </div>
            </section>
          </form>

          <form className="card stack-md" onSubmit={handleSave}>
            <div className="card-header">
              <div>
                <h2>Login Email Alerts (SMTP)</h2>
                <p>Send a real &ldquo;You are logged in&rdquo; email via Gmail App Password or any SMTP server</p>
              </div>
              <Mail size={19} className="muted-icon" />
            </div>

            <label className="checkbox-field">
              <input
                type="checkbox"
                checked={form.smtp_enabled}
                onChange={(e) => setForm({ ...form, smtp_enabled: e.target.checked })}
              />
              <span>Enable email confirmation alert on every login</span>
            </label>

            <div className="grid-3">
              <label className="field">
                <span>SMTP Host</span>
                <input
                  value={form.smtp_host}
                  onChange={(e) => setForm({ ...form, smtp_host: e.target.value })}
                  placeholder="smtp.gmail.com"
                />
              </label>
              <label className="field">
                <span>SMTP Port</span>
                <input
                  type="number"
                  value={form.smtp_port}
                  onChange={(e) => setForm({ ...form, smtp_port: e.target.value })}
                  placeholder="587"
                />
              </label>
              <label className="field">
                <span>Sender Email (From)</span>
                <input
                  value={form.smtp_from}
                  onChange={(e) => setForm({ ...form, smtp_from: e.target.value })}
                  placeholder="Optional (defaults to SMTP user)"
                />
              </label>
            </div>

            <div className="grid-2">
              <label className="field">
                <span>SMTP Username / Gmail</span>
                <input
                  value={form.smtp_user}
                  onChange={(e) => setForm({ ...form, smtp_user: e.target.value })}
                  placeholder="yourname@gmail.com"
                />
              </label>
              <label className="field">
                <span>
                  <KeyRound size={12} /> SMTP App Password{' '}
                  {form.has_smtp_password && (
                    <em className="muted-xs">(encrypted: {form.masked_smtp_password})</em>
                  )}
                </span>
                <input
                  type="password"
                  value={form.smtp_password}
                  onChange={(e) => setForm({ ...form, smtp_password: e.target.value })}
                  placeholder={form.has_smtp_password ? 'Leave blank to keep existing password' : '16-char Gmail App Password'}
                />
              </label>
            </div>

            <div className="btn-row">
              <button type="submit" className="btn btn-primary" disabled={saving}>
                <Save size={14} /> Save Email Settings
              </button>
              <button type="button" className="btn btn-secondary" onClick={handleTestEmail} disabled={testingEmail}>
                <Mail size={14} /> {testingEmail ? 'Sending…' : 'Send Test Email'}
              </button>
            </div>
          </form>

          {dbSummary && (
            <section className="card stack-md">
              <div className="card-header">
                <div>
                  <h2>SQL Database Explorer</h2>
                  <p>
                    Engine: <strong>{dbSummary.engine}</strong> · File: <span className="mono-xs">{dbSummary.storage_location}</span>
                  </p>
                </div>
                <Database size={19} className="muted-icon" />
              </div>

              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>SQL TABLE</th>
                      <th>ISOLATION SCOPE</th>
                      <th>STORED ROWS</th>
                    </tr>
                  </thead>
                  <tbody>
                    {dbSummary.tables.map((t) => (
                      <tr key={t.table}>
                        <td className="mono">{t.table}</td>
                        <td><StatusPill status="neutral">{t.scope}</StatusPill></td>
                        <td className="mono"><strong>{t.rows}</strong></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="code-label">1. Stored Account / Email Table (`users`)</div>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>USER ID</th>
                      <th>USERNAME</th>
                      <th>EMAIL</th>
                      <th>CREATED</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(dbSummary.stored_users_preview || []).map((u) => (
                      <tr key={u.id}>
                        <td className="mono">#{u.id}</td>
                        <td><strong>{u.username || '—'}</strong></td>
                        <td>{u.email}</td>
                        <td className="muted">{u.created_at || '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="code-label">2. Stored Uploaded Documents Table (`documents`)</div>
              {dbSummary.stored_documents_preview?.length > 0 ? (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>DOC ID</th>
                        <th>FILENAME</th>
                        <th>CHARACTERS</th>
                        <th>CHUNKS</th>
                      </tr>
                    </thead>
                    <tbody>
                      {dbSummary.stored_documents_preview.map((d) => (
                        <tr key={d.id}>
                          <td className="mono">#{d.id}</td>
                          <td><strong>{d.filename}</strong></td>
                          <td className="mono">{d.characters_extracted}</td>
                          <td className="mono">{d.total_chunks}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p className="muted-xs">No documents uploaded yet for this user.</p>
              )}

              <div className="code-label">3. Stored Dataset Questions Table (`dataset_questions`)</div>
              {dbSummary.stored_questions_preview?.length > 0 ? (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>ID</th>
                        <th>DATASET</th>
                        <th>QUESTION</th>
                        <th>EXPECTED ANSWER</th>
                      </tr>
                    </thead>
                    <tbody>
                      {dbSummary.stored_questions_preview.map((q) => (
                        <tr key={q.id}>
                          <td className="mono">#{q.id}</td>
                          <td>{q.dataset_name}</td>
                          <td className="wrap-cell">{q.question}</td>
                          <td className="wrap-cell muted">{q.expected_answer || '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p className="muted-xs">No dataset questions stored yet for this user.</p>
              )}
            </section>
          )}

          {security && (
            <section className="card">
              <div className="card-header">
                <div>
                  <h2>Security &amp; Evaluation Engine Status</h2>
                  <p>Active runtime protections and deterministic fallback mode</p>
                </div>
                <ShieldCheck size={20} className="text-success" />
              </div>
              <div className="metrics-strip">
                <div className="metric-box">
                  <span>Auth &amp; Isolation</span>
                  <strong><CheckCircle2 size={13} /> {security.user_isolation}</strong>
                </div>
                <div className="metric-box">
                  <span>Credential Encryption</span>
                  <strong className="mono-xs">{security.credential_encryption}</strong>
                </div>
                <div className="metric-box">
                  <span>SSRF Guard</span>
                  <strong>{security.ssrf_protection}</strong>
                </div>
                <div className="metric-box">
                  <span>Similarity Backend</span>
                  <strong className="mono-xs">{security.similarity_backend}</strong>
                </div>
              </div>
            </section>
          )}

          {methodology?.metrics && (
            <section className="card">
              <div className="card-header">
                <div>
                  <h2>Evaluation Methodology Reference</h2>
                  <p>Exact formulas and heuristic boundaries used across the platform</p>
                </div>
              </div>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>METRIC</th>
                      <th>METHOD TYPE</th>
                      <th>DEFINITION</th>
                      <th>REQUIRED INPUTS</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(methodology.metrics).map(([name, info]) => (
                      <tr key={name}>
                        <td className="mono">{name}</td>
                        <td><StatusPill status="neutral">{info.type}</StatusPill></td>
                        <td className="wrap-cell">{info.description}</td>
                        <td className="mono-xs muted">{(info.requires || []).join(', ')}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
        </>
      )}
    </div>
  );
}
