import { useEffect, useState } from 'react';
import {
  AlertOctagon,
  CheckCircle2,
  Download,
  Gauge,
  Info,
} from 'lucide-react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { downloadBenchmarkReport, getBenchmarkDetail, getBenchmarks } from '../services/api';
import { useToast } from '../context/toastState';
import {
  Banner,
  EmptyState,
  KpiCard,
  PageHeader,
  SkeletonRows,
  StatusPill,
} from '../components/UI';
import { fmtMs, fmtNum, fmtPct } from '../utils/format';

export default function EvaluationResultsPage() {
  const { runId } = useParams();
  const navigate = useNavigate();
  const { pushToast } = useToast();

  const [runs, setRuns] = useState([]);
  const [selectedId, setSelectedId] = useState(runId || '');
  const [detail, setDetail] = useState(null);
  const [expandAllProofs, setExpandAllProofs] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    getBenchmarks()
      .then((res) => {
        const list = res.runs || [];
        setRuns(list);
        if (!runId && list.length) {
          setSelectedId(String(list[0].id));
        } else if (runId) {
          setSelectedId(String(runId));
        } else {
          setLoading(false);
        }
      })
      .catch((err) => {
        setError(err.message);
        setLoading(false);
      });
  }, [runId]);

  useEffect(() => {
    if (!selectedId) return;
    let active = true;
    getBenchmarkDetail(selectedId)
      .then((res) => {
        if (active) {
          setDetail(res);
          setError('');
        }
      })
      .catch((err) => active && setError(err.message))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, [selectedId]);

  async function handleExport(format) {
    if (!selectedId) return;
    try {
      const blob = await downloadBenchmarkReport(selectedId, format);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `benchmark-report-${selectedId}.${format}`;
      a.click();
      URL.revokeObjectURL(url);
      pushToast(`Exported ${format.toUpperCase()} report`, 'success');
    } catch (err) {
      pushToast(err.message, 'error');
    }
  }

  const run = detail?.run;
  const sm = run?.summary_metrics || {};
  const results = detail?.results || [];
  const methodology = detail?.methodology || {};
  const perQuestionChart = results.map((r, i) => {
    const m = r.metrics || {};
    return {
      name: `Q${i + 1}`,
      Correctness: m.answer_correctness != null ? Number((m.answer_correctness * 100).toFixed(1)) : 0,
      Faithfulness: m.faithfulness?.score != null ? Number((m.faithfulness.score * 100).toFixed(1)) : 0,
      Relevance: m.answer_relevance != null ? Number((m.answer_relevance * 100).toFixed(1)) : 0,
      Latency: r.latency_ms ?? 0,
    };
  });

  return (
    <div className="page-stack">
      <PageHeader
        eyebrow="DETAILED TELEMETRY"
        title="Evaluation Results"
        description="Inspect deterministic IR metrics, answer quality estimates, latency percentiles, retrieved contexts, and failure evidence."
        actions={
          selectedId && (
            <div className="btn-row">
              <button className="btn btn-secondary btn-sm" onClick={() => handleExport('csv')}>
                <Download size={14} /> CSV
              </button>
              <button className="btn btn-secondary btn-sm" onClick={() => handleExport('json')}>
                <Download size={14} /> JSON
              </button>
              <button className="btn btn-primary btn-sm" onClick={() => handleExport('pdf')}>
                <Download size={14} /> PDF Report
              </button>
            </div>
          )
        }
      />

      <Banner message={error} onClose={() => setError('')} />

      {runs.length > 0 && (
        <section className="card toolbar-card">
          <label className="field-inline">
            <span>Benchmark Run:</span>
            <select
              value={selectedId}
              onChange={(e) => {
                setSelectedId(e.target.value);
                navigate(`/results/${e.target.value}`);
              }}
            >
              {runs.map((r) => (
                <option key={r.id} value={r.id}>
                  Run #{r.id} — {r.system_name} on {r.dataset_name} ({r.status})
                </option>
              ))}
            </select>
          </label>
          {run && (
            <div className="btn-row">
              <StatusPill status={run.status}>{run.status}</StatusPill>
              <span className="muted-xs">
                {run.completed_questions}/{run.total_questions} questions · {run.failed_questions} flagged
              </span>
            </div>
          )}
        </section>
      )}

      {loading ? (
        <section className="card">
          <SkeletonRows count={5} />
        </section>
      ) : !detail ? (
        <section className="card">
          <EmptyState
            icon={Gauge}
            title="No benchmark results selected"
            description="Run a benchmark first to inspect per-question metrics and retrieval diagnostics."
            action={
              <Link className="btn btn-primary" to="/benchmarks">
                Go to Benchmark Runs
              </Link>
            }
          />
        </section>
      ) : (
        <>
          <div className="kpi-grid">
            <KpiCard label="Answer Correctness" value={fmtPct(sm.avg_correctness)} hint="Deterministic + similarity" />
            <KpiCard label="Semantic Similarity" value={fmtPct(sm.avg_semantic_similarity)} hint="Vs expected answer" />
            <KpiCard label="Faithfulness (Est.)" value={fmtPct(sm.avg_faithfulness)} hint="Heuristic claim grounding" />
            <KpiCard label="Answer Relevance" value={fmtPct(sm.avg_answer_relevance)} hint="Question alignment" />
            <KpiCard label="Success Rate" value={fmtPct(sm.success_rate)} hint={`Error rate: ${fmtPct(sm.error_rate)}`} />
          </div>

          <section className="card">
            <div className="card-header">
              <div>
                <h2>Retrieval & Performance Breakdown</h2>
                <p>Metrics marked N/A require retrieved contexts or ground-truth doc/chunk references not exposed for this run.</p>
              </div>
            </div>
            <div className="metrics-strip">
              <div className="metric-box">
                <span>Precision@K</span>
                <strong>{fmtPct(sm.avg_precision_at_k)}</strong>
              </div>
              <div className="metric-box">
                <span>Recall@K</span>
                <strong>{fmtPct(sm.avg_recall_at_k)}</strong>
              </div>
              <div className="metric-box">
                <span>F1@K</span>
                <strong>{fmtPct(sm.avg_f1_at_k)}</strong>
              </div>
              <div className="metric-box">
                <span>MRR</span>
                <strong>{fmtNum(sm.mrr)}</strong>
              </div>
              <div className="metric-box">
                <span>MAP</span>
                <strong>{fmtNum(sm.map)}</strong>
              </div>
              <div className="metric-box">
                <span>NDCG@K</span>
                <strong>{fmtNum(sm.avg_ndcg_at_k)}</strong>
              </div>
              <div className="metric-box">
                <span>Avg / P50 / P95</span>
                <strong className="mono-xs">
                  {fmtMs(sm.avg_latency_ms)} / {fmtMs(sm.p50_latency_ms)} / {fmtMs(sm.p95_latency_ms)}
                </strong>
              </div>
              <div className="metric-box">
                <span>Tokens / Est. Cost</span>
                <strong className="mono-xs">
                  {sm.token_usage ? `${sm.token_usage.total_tokens} tok` : 'N/A'}
                  {sm.total_estimated_cost_usd != null ? ` · $${sm.total_estimated_cost_usd.toFixed(4)}` : ''}
                </strong>
              </div>
            </div>
          </section>

          <section className="card">
            <div className="card-header">
              <div>
                <h2>Per-Question Quality &amp; Latency Graphs</h2>
                <p>Visual proof of how each individual question scored across correctness, faithfulness, relevance, and latency</p>
              </div>
            </div>
            <div className="grid-2">
              <div className="chart-box">
                <ResponsiveContainer width="100%" height={240}>
                  <BarChart data={perQuestionChart} margin={{ top: 8, right: 10, left: -12, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                    <XAxis dataKey="name" tick={{ fontSize: 11, fill: 'var(--muted)' }} />
                    <YAxis domain={[0, 100]} unit="%" tick={{ fontSize: 11, fill: 'var(--muted)' }} />
                    <Tooltip
                      contentStyle={{
                        background: 'var(--surface)',
                        border: '1px solid var(--border)',
                        borderRadius: 8,
                        fontSize: 12,
                      }}
                    />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Bar dataKey="Correctness" fill="#6366f1" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="Faithfulness" fill="#10b981" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="Relevance" fill="#3b82f6" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
              <div className="chart-box">
                <ResponsiveContainer width="100%" height={240}>
                  <BarChart data={perQuestionChart} margin={{ top: 8, right: 10, left: -6, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                    <XAxis dataKey="name" tick={{ fontSize: 11, fill: 'var(--muted)' }} />
                    <YAxis unit="ms" tick={{ fontSize: 11, fill: 'var(--muted)' }} />
                    <Tooltip
                      contentStyle={{
                        background: 'var(--surface)',
                        border: '1px solid var(--border)',
                        borderRadius: 8,
                        fontSize: 12,
                      }}
                    />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Bar dataKey="Latency" name="Latency (ms)" fill="#8b5cf6" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </section>

          <section className="card">
            <div className="card-header">
              <div>
                <h2>Question-by-Question Evaluation ({results.length})</h2>
                <p>Every score shows exact math formulas, matched/missing key tokens, claim grounding, and rank proof</p>
              </div>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => setExpandAllProofs((v) => !v)}
              >
                <CheckCircle2 size={14} /> {expandAllProofs ? 'Collapse Extra Rows' : 'Expand All Proofs'}
              </button>
            </div>
            <div className="stack-sm">
              {results.map((r, idx) => {
                const m = r.metrics || {};
                const ret = m.retrieval || {};
                const faith = m.faithfulness || {};
                const ctxList = r.retrieved_contexts || [];
                const citeList = r.citations || [];
                const fallbackSources = ctxList.map((ctx, ci) => {
                  const cObj = citeList[ci] || {};
                  const pg = ctx.page_number ?? cObj.page_number ?? null;
                  const fname = ctx.filename || cObj.filename || cObj.source || ctx.doc_id || 'Uploaded Document';
                  const cid = ctx.chunk_id ?? cObj.chunk_id ?? null;
                  return {
                    rank: ci + 1,
                    filename: fname,
                    page_number: pg,
                    chunk_id: cid,
                    relevance_score: ctx.relevance_score ?? cObj.relevance_score ?? null,
                    excerpt: (ctx.text || '').slice(0, 260),
                  };
                });
                const sv = m.source_verification || {
                  available: fallbackSources.length > 0,
                  page_numbers: [...new Set(fallbackSources.map((s) => s.page_number).filter((p) => p != null))],
                  verified_sources: fallbackSources,
                  message: fallbackSources.some((s) => s.page_number != null)
                    ? `Doubt this result? Open the PDF and check ${fallbackSources
                        .filter((s) => s.page_number != null)
                        .map((s) => `Page ${s.page_number} of ${s.filename}`)
                        .join(', ')} to match and verify the answer word-for-word.`
                    : fallbackSources.length > 0
                      ? 'Doubt this result? Check and match the answer against the Retrieved Context snippet(s) below.'
                      : 'Source page verification is unavailable because no retrieved contexts were exposed.',
                };
                const pageList = sv.page_numbers || [];
                return (
                  <details
                    key={`${r.id}-${expandAllProofs}`}
                    open={expandAllProofs || idx === 0}
                    className={`result-row-card ${r.failures?.length ? 'has-failure' : ''}`}
                  >
                    <summary className="result-summary">
                      <div className="result-summary-left">
                        <span className="mono-xs muted">#{idx + 1}</span>
                        <strong>{r.question}</strong>
                      </div>
                      <div className="result-summary-right">
                        {pageList.length > 0 && (
                          <span className="pill pill-neutral mono-xs">
                            PDF Page {pageList.join(', ')}
                          </span>
                        )}
                        {r.failures?.length > 0 ? (
                          r.failures.map((f, fi) => (
                            <StatusPill key={fi} status={f.severity}>
                              {f.category.replaceAll('_', ' ')}
                            </StatusPill>
                          ))
                        ) : (
                          <StatusPill status="healthy">pass</StatusPill>
                        )}
                        <span className="mono-xs">Corr: {fmtPct(m.answer_correctness)}</span>
                        <span className="mono-xs">Faith: {fmtPct(faith.score)}</span>
                        <span className="mono-xs muted">{fmtMs(r.latency_ms)}</span>
                      </div>
                    </summary>

                    <div className="result-detail-body">
                      {!r.success && (
                        <Banner
                          type="error"
                          message={`API Error (${r.error_type || 'error'}): ${r.error_message || 'Request failed'}`}
                        />
                      )}

                      <div className="grid-2">
                        <div className="code-box">
                          <span className="code-label">Expected Answer</span>
                          <p>{r.expected_answer || 'Not provided in dataset'}</p>
                        </div>
                        <div className="code-box">
                          <span className="code-label">Actual Chatbot Answer</span>
                          <p>{r.actual_answer || '—'}</p>
                        </div>
                      </div>

                      <div className="proof-panel">
                        <div className="code-label">Source Verification — Check &amp; Match in PDF</div>
                        <div className="proof-block">
                          <span>{sv.message}</span>
                          {sv.verified_sources?.length > 0 && (
                            <div className="stack-sm" style={{ marginTop: 6 }}>
                              {sv.verified_sources.map((vs) => (
                                <div key={vs.rank} className="context-card">
                                  <div className="context-card-head">
                                    <span>
                                      Rank #{vs.rank} · {vs.filename}
                                      {vs.page_number != null ? ` · Page ${vs.page_number}` : ''}
                                      {vs.chunk_id != null ? ` · Chunk #${vs.chunk_id}` : ''}
                                    </span>
                                    {vs.relevance_score != null && (
                                      <span className="mono-xs">{(Number(vs.relevance_score) * 100).toFixed(1)}%</span>
                                    )}
                                  </div>
                                  {vs.excerpt && <p>{vs.excerpt}</p>}
                                </div>
                              ))}
                            </div>
                          )}
                        </div>
                      </div>

                      <div className="metrics-strip">
                        <div className="metric-box">
                          <span>Correctness</span>
                          <strong>{fmtPct(m.answer_correctness)}</strong>
                        </div>
                        <div className="metric-box">
                          <span>Similarity ({m.similarity_backend || 'auto'})</span>
                          <strong>{fmtPct(m.semantic_similarity)}</strong>
                        </div>
                        <div className="metric-box">
                          <span>Relevance</span>
                          <strong>{fmtPct(m.answer_relevance)}</strong>
                        </div>
                        <div className="metric-box">
                          <span>Completeness</span>
                          <strong>{fmtPct(m.completeness)}</strong>
                        </div>
                        <div className="metric-box">
                          <span>Context Rel.</span>
                          <strong>{fmtPct(m.context_relevance)}</strong>
                        </div>
                        <div className="metric-box">
                          <span>Hallucination Risk</span>
                          <strong>{fmtPct(m.hallucination_risk)}</strong>
                        </div>
                        <div className="metric-box">
                          <span>Retrieval P@K / R@K</span>
                          <strong>
                            {ret.available ? `${fmtPct(ret.precision_at_k)} / ${fmtPct(ret.recall_at_k)}` : 'Unavailable'}
                          </strong>
                        </div>
                        <div className="metric-box">
                          <span>MRR / NDCG@K</span>
                          <strong>
                            {ret.available ? `${fmtNum(ret.mrr)} / ${fmtNum(ret.ndcg_at_k)}` : 'Unavailable'}
                          </strong>
                        </div>
                      </div>

                      {m.llm_judge?.available && (
                        <div className="info-banner">
                          <Info size={15} />
                          <span>
                            <strong>LLM Judge ({m.llm_judge.model}):</strong> Correctness {fmtPct(m.llm_judge.correctness)} ·
                            Faithfulness {fmtPct(m.llm_judge.faithfulness)} · {m.llm_judge.rationale}
                          </span>
                        </div>
                      )}

                      {(m.correctness_proof || faith.claim_breakdown?.length > 0 || ret.rank_breakdown?.length > 0) && (
                        <div className="proof-panel">
                          <div className="code-label">Score Proof &amp; Evidence Breakdown (Basis of Outcome)</div>
                          {m.correctness_proof && (
                            <div className="proof-block">
                              <strong>Correctness Formula:</strong>{' '}
                              <span className="mono-xs">{m.correctness_proof.formula}</span>
                              <div className="proof-tags">
                                <span className="muted-xs">
                                  Matched key tokens ({m.correctness_proof.matched_key_tokens?.length || 0}):{' '}
                                  {m.correctness_proof.matched_key_tokens?.join(', ') || 'none'}
                                </span>
                                {m.correctness_proof.missing_key_tokens?.length > 0 && (
                                  <span className="muted-xs text-danger">
                                    Missing expected tokens: {m.correctness_proof.missing_key_tokens.join(', ')}
                                  </span>
                                )}
                                {m.correctness_proof.expected_numbers?.length > 0 && (
                                  <span className="muted-xs">
                                    Numbers check — Expected: [{m.correctness_proof.expected_numbers.join(', ')}] vs Actual: [
                                    {m.correctness_proof.actual_numbers?.join(', ') || 'none'}]
                                  </span>
                                )}
                              </div>
                            </div>
                          )}

                          {faith.claim_breakdown?.length > 0 && (
                            <div className="proof-block">
                              <strong>
                                Faithfulness Claim Grounding ({faith.supported_claims}/{faith.total_claims} claims supported):
                              </strong>
                              <div className="stack-sm" style={{ marginTop: 4 }}>
                                {faith.claim_breakdown.map((cb, ci) => (
                                  <div key={ci} className="proof-claim-row">
                                    <StatusPill status={cb.supported ? 'healthy' : 'failed'}>
                                      {cb.supported ? 'supported' : 'unsupported'} ({Math.round(cb.support_score * 100)}%)
                                    </StatusPill>
                                    <span>{cb.claim}</span>
                                    {cb.unsupported_numbers?.length > 0 && (
                                      <span className="mono-xs text-danger">
                                        [ungrounded numbers: {cb.unsupported_numbers.join(', ')}]
                                      </span>
                                    )}
                                  </div>
                                ))}
                              </div>
                            </div>
                          )}

                          {ret.available && ret.rank_breakdown?.length > 0 && (
                            <div className="proof-block">
                              <strong>Retrieval Rank Proof ({ret.method}):</strong>{' '}
                              <span className="mono-xs">{ret.formula_summary}</span>
                              <div className="citation-strip" style={{ marginTop: 4 }}>
                                {ret.rank_breakdown.map((rb) => (
                                  <span key={rb.rank} className={`pill ${rb.relevant ? 'pill-healthy' : 'pill-neutral'}`}>
                                    Rank #{rb.rank}: {rb.label} {rb.relevant ? '✓' : '✗'}
                                  </span>
                                ))}
                              </div>
                            </div>
                          )}
                        </div>
                      )}

                      {r.failures?.length > 0 && (
                        <div className="failure-list-inline">
                          {r.failures.map((f, fi) => (
                            <div key={fi} className="inline-failure-item">
                              <AlertOctagon size={14} />
                              <span>
                                <strong>{f.category}</strong> ({f.classification_method}): {f.reason}
                              </span>
                            </div>
                          ))}
                        </div>
                      )}

                      {r.retrieved_contexts?.length > 0 ? (
                        <div className="code-box">
                          <span className="code-label">Retrieved Contexts ({r.retrieved_contexts.length})</span>
                          <pre>{JSON.stringify(r.retrieved_contexts, null, 2)}</pre>
                        </div>
                      ) : (
                        <p className="muted-xs">No retrieved contexts were exposed by this RAG system.</p>
                      )}
                    </div>
                  </details>
                );
              })}
            </div>
          </section>

          {Object.keys(methodology).length > 0 && (
            <section className="card">
              <div className="card-header">
                <div>
                  <h2>Metric Definitions & Methodology</h2>
                  <p>Explicit distinction between deterministic IR, similarity heuristics, and optional LLM judge</p>
                </div>
              </div>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>METRIC</th>
                      <th>CLASSIFICATION</th>
                      <th>METHODOLOGY</th>
                      <th>REQUIRED INPUTS</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(methodology).map(([k, info]) => (
                      <tr key={k}>
                        <td className="mono">{k}</td>
                        <td>
                          <StatusPill status="neutral">{info.type}</StatusPill>
                        </td>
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
