import { useEffect, useState } from 'react';
import {
  AlertOctagon,
  ArrowRight,
  Clock,
  Database,
  FlaskConical,
  Gauge,
  MessageSquareCode,
  Plug,
  RefreshCw,
  Server,
} from 'lucide-react';
import { Link, useNavigate } from 'react-router-dom';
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
import { getDashboard } from '../services/api';
import {
  Banner,
  EmptyState,
  KpiCard,
  PageHeader,
  SkeletonRows,
  StatusPill,
} from '../components/UI';
import { fmtDate, fmtMs, fmtPct } from '../utils/format';

export default function DashboardPage() {
  const navigate = useNavigate();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  async function load() {
    setLoading(true);
    setError('');
    try {
      const res = await getDashboard();
      setData(res);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    let active = true;
    getDashboard()
      .then((res) => active && setData(res))
      .catch((err) => active && setError(err.message))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, []);

  const chartData = (data?.system_comparison_overview || []).map((item) => ({
    name: item.system_name.length > 18 ? item.system_name.slice(0, 16) + '…' : item.system_name,
    Correctness: item.avg_correctness != null ? Number((item.avg_correctness * 100).toFixed(1)) : 0,
    Faithfulness: item.avg_faithfulness != null ? Number((item.avg_faithfulness * 100).toFixed(1)) : 0,
    Relevance: item.avg_answer_relevance != null ? Number((item.avg_answer_relevance * 100).toFixed(1)) : 0,
    AvgLatency: item.avg_latency_ms ?? 0,
    P95Latency: item.p95_latency_ms ?? 0,
  }));

  return (
    <div className="page-stack">
      <PageHeader
        eyebrow="LAB TELEMETRY"
        title="Evaluation Overview"
        description="Live RAG quality metrics, external chatbot benchmarks, and failure telemetry from your stored runs."
        actions={
          <>
            <button className="btn btn-secondary" onClick={load} disabled={loading}>
              <RefreshCw size={15} /> Refresh
            </button>
            <Link className="btn btn-primary" to="/benchmarks">
              <FlaskConical size={15} /> Run Benchmark
            </Link>
          </>
        }
      />

      <Banner message={error} onClose={() => setError('')} />

      {!loading && (data?.total_benchmark_runs ?? 0) === 0 && (
        <div className="info-banner">
          <FlaskConical size={16} />
          <span>
            <strong>Why are charts empty?</strong> Connection tests and Playground chats do not create benchmark analytics.
            Go to <Link to="/datasets" className="link-inline">Datasets</Link> (load or import a dataset) →{' '}
            <Link to="/benchmarks" className="link-inline">Benchmark Runs</Link> → <strong>Execute Benchmark</strong> to populate graphs, Evaluation Results, Failure Analysis, and PDF Reports.
          </span>
        </div>
      )}

      <div className="kpi-grid">
        <KpiCard
          label="RAG Systems"
          value={loading ? '—' : data?.total_rag_systems ?? 0}
          hint="External APIs & built-in baseline"
          icon={Server}
          tone="indigo"
        />
        <KpiCard
          label="Benchmark Runs"
          value={loading ? '—' : data?.total_benchmark_runs ?? 0}
          hint={`${data?.total_datasets ?? 0} datasets configured`}
          icon={FlaskConical}
          tone="blue"
        />
        <KpiCard
          label="Questions Tested"
          value={loading ? '—' : data?.total_questions_tested ?? 0}
          hint={`${data?.total_documents ?? 0} docs · ${data?.total_chunks ?? 0} chunks`}
          icon={Database}
          tone="slate"
        />
        <KpiCard
          label="Avg Correctness"
          value={loading ? '—' : fmtPct(data?.avg_correctness)}
          hint="Across completed benchmark runs"
          icon={Gauge}
          tone="green"
        />
        <KpiCard
          label="Avg Latency"
          value={loading ? '—' : fmtMs(data?.avg_latency_ms)}
          hint="End-to-end response time"
          icon={Clock}
          tone="amber"
        />
      </div>

      <div className="grid-2-1">
        <section className="card">
          <div className="card-header">
            <div>
              <h2>RAG System Comparison Overview</h2>
              <p>Latest benchmark quality scores (%) by connected RAG system</p>
            </div>
            <Link className="link-inline" to="/comparison">
              Full comparison <ArrowRight size={14} />
            </Link>
          </div>
          {loading ? (
            <SkeletonRows count={4} />
          ) : chartData.length === 0 ? (
            <EmptyState
              icon={Plug}
              title="No benchmark comparisons yet"
              description="Connect an external RAG chatbot or use the built-in RAG, import/load a dataset, and run a benchmark to populate real comparison metrics."
              action={
                <div className="btn-row">
                  <Link className="btn btn-primary btn-sm" to="/integrations">
                    Connect RAG API
                  </Link>
                  <Link className="btn btn-secondary btn-sm" to="/datasets">
                    Datasets
                  </Link>
                  <Link className="btn btn-secondary btn-sm" to="/benchmarks">
                    Run Benchmark
                  </Link>
                </div>
              }
            />
          ) : (
            <div className="grid-2">
              <div className="chart-box">
                <ResponsiveContainer width="100%" height={250}>
                  <BarChart data={chartData} margin={{ top: 10, right: 12, left: -12, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                    <XAxis dataKey="name" tick={{ fontSize: 11, fill: 'var(--muted)' }} />
                    <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: 'var(--muted)' }} unit="%" />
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
                <ResponsiveContainer width="100%" height={250}>
                  <BarChart data={chartData} margin={{ top: 10, right: 12, left: -6, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                    <XAxis dataKey="name" tick={{ fontSize: 11, fill: 'var(--muted)' }} />
                    <YAxis tick={{ fontSize: 11, fill: 'var(--muted)' }} unit="ms" />
                    <Tooltip
                      contentStyle={{
                        background: 'var(--surface)',
                        border: '1px solid var(--border)',
                        borderRadius: 8,
                        fontSize: 12,
                      }}
                    />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Bar dataKey="AvgLatency" name="Avg Latency (ms)" fill="#8b5cf6" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="P95Latency" name="P95 Latency (ms)" fill="#f59e0b" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
              {(data?.failure_breakdown || []).length > 0 && (
                <div className="chart-box" style={{ gridColumn: '1 / -1', marginTop: 10 }}>
                  <div className="muted-xs" style={{ marginBottom: 6, fontWeight: 600 }}>
                    Failure Categories Distribution (Across All Runs)
                  </div>
                  <ResponsiveContainer width="100%" height={200}>
                    <BarChart data={data.failure_breakdown} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                      <XAxis dataKey="category" tick={{ fontSize: 11, fill: 'var(--muted)' }} />
                      <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: 'var(--muted)' }} />
                      <Tooltip
                        contentStyle={{
                          background: 'var(--surface)',
                          border: '1px solid var(--border)',
                          borderRadius: 8,
                          fontSize: 12,
                        }}
                      />
                      <Bar dataKey="count" name="Failures" fill="#ef4444" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>
          )}
        </section>

        <section className="card">
          <div className="card-header">
            <div>
              <h2>Latest Failures</h2>
              <p>Evidence-backed issues flagged across runs</p>
            </div>
            <Link className="link-inline" to="/failures">
              Inspect all <ArrowRight size={14} />
            </Link>
          </div>
          {loading ? (
            <SkeletonRows count={4} />
          ) : (data?.latest_failures || []).length === 0 ? (
            <EmptyState
              icon={AlertOctagon}
              title="No failure records"
              description="Flagged hallucinations, retrieval misses, incorrect answers, and API errors will appear here."
            />
          ) : (
            <div className="compact-list">
              {data.latest_failures.map((f) => (
                <button
                  key={f.id}
                  type="button"
                  className="compact-list-item"
                  onClick={() => navigate(`/failures?benchmark_run_id=${f.benchmark_run_id}`)}
                >
                  <div className="compact-item-top">
                    <StatusPill status={f.severity}>{f.category.replaceAll('_', ' ')}</StatusPill>
                    <span className="mono-xs muted">{f.system_name}</span>
                  </div>
                  <div className="compact-item-title">{f.question}</div>
                  <div className="compact-item-sub">{f.reason}</div>
                </button>
              ))}
            </div>
          )}
        </section>
      </div>

      <section className="card">
        <div className="card-header">
          <div>
            <h2>Recent Benchmark Activity</h2>
            <p>Click any benchmark run to inspect question-level scores and failure reasons</p>
          </div>
          <div className="btn-row">
            <Link className="btn btn-secondary btn-sm" to="/playground">
              <MessageSquareCode size={14} /> Playground
            </Link>
            <Link className="btn btn-secondary btn-sm" to="/benchmarks">
              View all runs
            </Link>
          </div>
        </div>
        {loading ? (
          <SkeletonRows count={3} />
        ) : (data?.recent_runs || []).length === 0 ? (
          <EmptyState
            icon={FlaskConical}
            title="No benchmark runs recorded"
            description="Run your first dataset against a connected RAG system to inspect correctness, faithfulness, IR metrics, and latency."
            action={
              <Link className="btn btn-primary btn-sm" to="/benchmarks">
                Launch Benchmark
              </Link>
            }
          />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>RUN</th>
                  <th>RAG SYSTEM</th>
                  <th>DATASET</th>
                  <th>STATUS</th>
                  <th>CORRECTNESS</th>
                  <th>FAITHFULNESS</th>
                  <th>AVG LATENCY</th>
                  <th>FAILURES</th>
                  <th>DATE</th>
                </tr>
              </thead>
              <tbody>
                {data.recent_runs.map((run) => (
                  <tr
                    key={run.id}
                    className="clickable-row"
                    onClick={() => navigate(`/results/${run.id}`)}
                  >
                    <td className="mono">#{run.id}</td>
                    <td><strong>{run.system_name}</strong></td>
                    <td>{run.dataset_name}</td>
                    <td>
                      <StatusPill status={run.status}>{run.status}</StatusPill>
                    </td>
                    <td>{fmtPct(run.summary_metrics?.avg_correctness)}</td>
                    <td>{fmtPct(run.summary_metrics?.avg_faithfulness)}</td>
                    <td className="mono">{fmtMs(run.summary_metrics?.avg_latency_ms)}</td>
                    <td>
                      <span className={run.failed_questions > 0 ? 'text-danger' : 'text-success'}>
                        {run.failed_questions}/{run.total_questions}
                      </span>
                    </td>
                    <td className="muted">{fmtDate(run.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
