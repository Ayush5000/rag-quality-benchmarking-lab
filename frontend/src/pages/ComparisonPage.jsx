import { useEffect, useState } from 'react';
import { GitCompare, Play, Sparkles } from 'lucide-react';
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
import { compareSystems, getComparisonRuns, getDatasets, getRagSystems, loadSampleDataset } from '../services/api';
import { useToast } from '../context/toastState';
import {
  Banner,
  EmptyState,
  PageHeader,
  SkeletonRows,
  StatusPill,
} from '../components/UI';
import { fmtMs, fmtNum, fmtPct } from '../utils/format';

export default function ComparisonPage() {
  const { pushToast } = useToast();
  const [systems, setSystems] = useState([]);
  const [datasets, setDatasets] = useState([]);
  const [selectedDatasetId, setSelectedDatasetId] = useState('');
  const [selectedSystemIds, setSelectedSystemIds] = useState([]);
  const [runs, setRuns] = useState([]);
  const [loading, setLoading] = useState(true);
  const [comparing, setComparing] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    Promise.all([getRagSystems(), getDatasets()])
      .then(async ([sRes, dRes]) => {
        if (!active) return;
        const sysList = sRes.systems || [];
        const dsList = dRes.datasets || [];
        setSystems(sysList);
        setDatasets(dsList);
        if (sysList.length >= 2) {
          setSelectedSystemIds(sysList.slice(0, 2).map((s) => s.id));
        } else if (sysList.length === 1) {
          setSelectedSystemIds([sysList[0].id]);
        }
        if (dsList.length) {
          setSelectedDatasetId(String(dsList[0].id));
          const cmp = await getComparisonRuns({ dataset_id: dsList[0].id });
          if (active) setRuns(cmp.runs || []);
        }
      })
      .catch((err) => active && setError(err.message))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, []);

  async function handleDatasetChange(newDsId) {
    setSelectedDatasetId(newDsId);
    if (!newDsId) {
      setRuns([]);
      return;
    }
    try {
      const cmp = await getComparisonRuns({ dataset_id: newDsId });
      setRuns(cmp.runs || []);
    } catch (err) {
      pushToast(err.message, 'error');
    }
  }

  async function handleLoadSampleDataset() {
    setComparing(true);
    try {
      const res = await loadSampleDataset();
      pushToast(`Loaded sample dataset (${res.imported_count} questions)`, 'success');
      const dsRes = await getDatasets();
      setDatasets(dsRes.datasets || []);
      setSelectedDatasetId(String(res.dataset.id));
    } catch (err) {
      pushToast(err.message, 'error');
    } finally {
      setComparing(false);
    }
  }

  function toggleSystem(id) {
    setSelectedSystemIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
    );
  }

  async function handleRunComparison(e) {
    e.preventDefault();
    if (selectedSystemIds.length < 2) {
      pushToast('Select at least 2 RAG systems to compare.', 'error');
      return;
    }
    if (!selectedDatasetId) {
      pushToast('Select a dataset.', 'error');
      return;
    }
    setComparing(true);
    setError('');
    try {
      const res = await compareSystems({
        rag_system_ids: selectedSystemIds,
        dataset_id: Number(selectedDatasetId),
      });
      setRuns(res.runs || []);
      pushToast(`Compared ${res.runs.length} systems on "${res.dataset_name}"`, 'success');
    } catch (err) {
      setError(err.message);
      pushToast(err.message, 'error');
    } finally {
      setComparing(false);
    }
  }

  const qualityChartData = runs.map((r) => {
    const sm = r.summary_metrics || {};
    return {
      name: r.system_name,
      Correctness: sm.avg_correctness != null ? Number((sm.avg_correctness * 100).toFixed(1)) : 0,
      Relevance: sm.avg_answer_relevance != null ? Number((sm.avg_answer_relevance * 100).toFixed(1)) : 0,
      Faithfulness: sm.avg_faithfulness != null ? Number((sm.avg_faithfulness * 100).toFixed(1)) : 0,
      'Recall@K': sm.avg_recall_at_k != null ? Number((sm.avg_recall_at_k * 100).toFixed(1)) : 0,
    };
  });

  const latencyChartData = runs.map((r) => {
    const sm = r.summary_metrics || {};
    return {
      name: r.system_name,
      'Avg Latency (ms)': sm.avg_latency_ms ?? 0,
      'P95 Latency (ms)': sm.p95_latency_ms ?? 0,
    };
  });

  return (
    <div className="page-stack">
      <PageHeader
        eyebrow="HEAD-TO-HEAD BENCHMARKING"
        title="System Comparison"
        description="Run the exact same benchmark dataset across multiple connected RAG systems and compare quality, retrieval, latency, and cost."
      />

      <Banner message={error} onClose={() => setError('')} />

      <section className="card">
        <div className="card-header">
          <div>
            <h2>Compare Multiple RAG Systems</h2>
            <p>Select a dataset and at least two RAG systems to execute a side-by-side benchmark</p>
          </div>
          {datasets.length === 0 && (
            <button type="button" className="btn btn-secondary btn-sm" onClick={handleLoadSampleDataset} disabled={comparing}>
              <Sparkles size={14} /> Load Sample Dataset (10 Qs)
            </button>
          )}
        </div>
        <form className="stack-md" onSubmit={handleRunComparison}>
          <div className="grid-2">
            <label className="field">
              <span>Benchmark Dataset</span>
              <select value={selectedDatasetId} onChange={(e) => handleDatasetChange(e.target.value)}>
                {datasets.length === 0 ? (
                  <option value="">No datasets available</option>
                ) : (
                  datasets.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.name} ({d.question_count} Qs)
                    </option>
                  ))
                )}
              </select>
            </label>
            <div className="field">
              <span>Systems to Compare ({selectedSystemIds.length} selected)</span>
              <div className="chip-select-group">
                {systems.map((s) => {
                  const active = selectedSystemIds.includes(s.id);
                  return (
                    <button
                      key={s.id}
                      type="button"
                      className={`chip-toggle ${active ? 'selected' : ''}`}
                      onClick={() => toggleSystem(s.id)}
                    >
                      {s.name}
                    </button>
                  );
                })}
              </div>
            </div>
          </div>
          <div>
            <button
              type="submit"
              className="btn btn-primary"
              disabled={comparing || selectedSystemIds.length < 2 || !selectedDatasetId}
            >
              <Play size={15} /> {comparing ? 'Running Multi-System Benchmark…' : 'Run Head-to-Head Comparison'}
            </button>
          </div>
        </form>
      </section>

      {loading ? (
        <section className="card">
          <SkeletonRows count={4} />
        </section>
      ) : runs.length === 0 ? (
        <section className="card">
          <EmptyState
            icon={GitCompare}
            title="No comparison runs for this dataset yet"
            description="Connect at least two RAG systems and run a comparison above to view side-by-side charts and tables."
          />
        </section>
      ) : (
        <>
          <div className="grid-2">
            <section className="card">
              <div className="card-header">
                <div>
                  <h2>Answer & Retrieval Quality (%)</h2>
                  <p>Higher is better across dataset questions</p>
                </div>
              </div>
              <div className="chart-box">
                <ResponsiveContainer width="100%" height={270}>
                  <BarChart data={qualityChartData} margin={{ top: 10, right: 10, left: -12, bottom: 0 }}>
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
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Bar dataKey="Correctness" fill="#6366f1" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="Relevance" fill="#3b82f6" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="Faithfulness" fill="#10b981" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="Recall@K" fill="#f59e0b" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </section>

            <section className="card">
              <div className="card-header">
                <div>
                  <h2>Latency Comparison (ms)</h2>
                  <p>Average vs P95 response latency (lower is faster)</p>
                </div>
              </div>
              <div className="chart-box">
                <ResponsiveContainer width="100%" height={270}>
                  <BarChart data={latencyChartData} margin={{ top: 10, right: 10, left: -6, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                    <XAxis dataKey="name" tick={{ fontSize: 11, fill: 'var(--muted)' }} />
                    <YAxis tick={{ fontSize: 11, fill: 'var(--muted)' }} />
                    <Tooltip
                      contentStyle={{
                        background: 'var(--surface)',
                        border: '1px solid var(--border)',
                        borderRadius: 8,
                        fontSize: 12,
                      }}
                    />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Bar dataKey="Avg Latency (ms)" fill="#8b5cf6" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="P95 Latency (ms)" fill="#ef4444" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </section>
          </div>

          <section className="card">
            <div className="card-header">
              <div>
                <h2>Comparison Matrix</h2>
                <p>Latest benchmark runs per system on the selected dataset</p>
              </div>
            </div>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>RAG SYSTEM</th>
                    <th>RUN</th>
                    <th>CORRECTNESS</th>
                    <th>RELEVANCE</th>
                    <th>FAITHFULNESS</th>
                    <th>P@K / R@K</th>
                    <th>MRR / NDCG</th>
                    <th>AVG LATENCY</th>
                    <th>P95 LATENCY</th>
                    <th>ERROR RATE</th>
                    <th>EST. COST</th>
                  </tr>
                </thead>
                <tbody>
                  {runs.map((r) => {
                    const sm = r.summary_metrics || {};
                    return (
                      <tr key={r.id}>
                        <td><strong>{r.system_name}</strong></td>
                        <td className="mono">#{r.id}</td>
                        <td>{fmtPct(sm.avg_correctness)}</td>
                        <td>{fmtPct(sm.avg_answer_relevance)}</td>
                        <td>{fmtPct(sm.avg_faithfulness)}</td>
                        <td>
                          {sm.avg_precision_at_k != null
                            ? `${fmtPct(sm.avg_precision_at_k)} / ${fmtPct(sm.avg_recall_at_k)}`
                            : 'N/A'}
                        </td>
                        <td>
                          {sm.mrr != null ? `${fmtNum(sm.mrr)} / ${fmtNum(sm.avg_ndcg_at_k)}` : 'N/A'}
                        </td>
                        <td className="mono">{fmtMs(sm.avg_latency_ms)}</td>
                        <td className="mono">{fmtMs(sm.p95_latency_ms)}</td>
                        <td>
                          <StatusPill status={(sm.error_rate || 0) > 0 ? 'failed' : 'healthy'}>
                            {fmtPct(sm.error_rate)}
                          </StatusPill>
                        </td>
                        <td className="mono">
                          {sm.total_estimated_cost_usd != null ? `$${sm.total_estimated_cost_usd.toFixed(4)}` : 'N/A'}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </div>
  );
}
