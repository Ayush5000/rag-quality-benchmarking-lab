import { useEffect, useState } from 'react';
import {
  Eye,
  FlaskConical,
  Play,
  RotateCw,
  Sparkles,
  Trash2,
} from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import {
  deleteBenchmarkRun,
  getBenchmarks,
  getDatasets,
  getRagSystems,
  loadSampleDataset,
  runBenchmark,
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
import { fmtDate, fmtMs, fmtPct } from '../utils/format';

export default function BenchmarksPage() {
  const navigate = useNavigate();
  const { pushToast } = useToast();
  const [runs, setRuns] = useState([]);
  const [systems, setSystems] = useState([]);
  const [datasets, setDatasets] = useState([]);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState('');

  const [selectedSystemId, setSelectedSystemId] = useState('');
  const [selectedDatasetId, setSelectedDatasetId] = useState('');
  const [topK, setTopK] = useState('');
  const [useLlmJudge, setUseLlmJudge] = useState(false);

  const [deleteTarget, setDeleteTarget] = useState(null);
  const [deleting, setDeleting] = useState(false);

  async function load() {
    setLoading(true);
    setError('');
    try {
      const [bRes, sRes, dRes] = await Promise.all([
        getBenchmarks(),
        getRagSystems(),
        getDatasets(),
      ]);
      setRuns(bRes.runs || []);
      const sysList = sRes.systems || [];
      const dsList = dRes.datasets || [];
      setSystems(sysList);
      setDatasets(dsList);
      if (sysList.length && !selectedSystemId) setSelectedSystemId(String(sysList[0].id));
      if (dsList.length && !selectedDatasetId) setSelectedDatasetId(String(dsList[0].id));
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    let active = true;
    Promise.all([getBenchmarks(), getRagSystems(), getDatasets()])
      .then(([bRes, sRes, dRes]) => {
        if (!active) return;
        setRuns(bRes.runs || []);
        const sysList = sRes.systems || [];
        const dsList = dRes.datasets || [];
        setSystems(sysList);
        setDatasets(dsList);
        if (sysList.length) setSelectedSystemId(String(sysList[0].id));
        if (dsList.length) setSelectedDatasetId(String(dsList[0].id));
      })
      .catch((err) => active && setError(err.message))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, []);

  async function handleRun(e) {
    e.preventDefault();
    if (!selectedSystemId || !selectedDatasetId) return;
    setRunning(true);
    setError('');
    try {
      const res = await runBenchmark({
        rag_system_id: Number(selectedSystemId),
        dataset_id: Number(selectedDatasetId),
        top_k: topK ? Number(topK) : null,
        use_llm_judge: useLlmJudge,
      });
      pushToast(`Benchmark #${res.run.id} completed (${res.run.completed_questions} questions)`, 'success');
      await load();
      navigate(`/results/${res.run.id}`);
    } catch (err) {
      setError(err.message);
      pushToast(err.message, 'error');
    } finally {
      setRunning(false);
    }
  }

  async function handleRerun(run) {
    if (!run.rag_system_id || !run.dataset_id) {
      pushToast('Cannot re-run because the original system or dataset was deleted.', 'error');
      return;
    }
    setRunning(true);
    try {
      const res = await runBenchmark({
        rag_system_id: run.rag_system_id,
        dataset_id: run.dataset_id,
        use_llm_judge: run.llm_judge_used,
      });
      pushToast(`Re-ran benchmark as #${res.run.id}`, 'success');
      await load();
    } catch (err) {
      pushToast(err.message, 'error');
    } finally {
      setRunning(false);
    }
  }

  async function handleLoadSampleDataset() {
    setRunning(true);
    try {
      const res = await loadSampleDataset();
      pushToast(`Loaded sample dataset (${res.imported_count} questions)`, 'success');
      setSelectedDatasetId(String(res.dataset.id));
      await load();
    } catch (err) {
      pushToast(err.message, 'error');
    } finally {
      setRunning(false);
    }
  }

  async function confirmDelete() {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      await deleteBenchmarkRun(deleteTarget.id);
      pushToast(`Deleted Benchmark #${deleteTarget.id}`, 'success');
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
        eyebrow="BENCHMARK RUNNER"
        title="Benchmark Runs"
        description="Execute repeatable benchmark datasets against any connected RAG system and inspect saved run metrics."
      />

      <Banner message={error} onClose={() => setError('')} />

      <section className="card">
        <div className="card-header">
          <div>
            <h2>Run New Benchmark</h2>
            <p>Submits every dataset question to the selected RAG system and computes quality, retrieval, latency, and failure telemetry.</p>
          </div>
          {datasets.length === 0 && (
            <button type="button" className="btn btn-secondary btn-sm" onClick={handleLoadSampleDataset} disabled={running}>
              <Sparkles size={14} /> Load Sample Dataset (10 Qs)
            </button>
          )}
        </div>
        <form className="run-form-bar" onSubmit={handleRun}>
          <label className="field">
            <span>RAG System</span>
            <select
              value={selectedSystemId}
              onChange={(e) => setSelectedSystemId(e.target.value)}
              required
            >
              {systems.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
          </label>

          <label className="field">
            <span>Benchmark Dataset</span>
            <select
              value={selectedDatasetId}
              onChange={(e) => setSelectedDatasetId(e.target.value)}
              required
            >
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

          <label className="field field-sm">
            <span>Top K Override</span>
            <input
              type="number"
              min={1}
              max={20}
              value={topK}
              onChange={(e) => setTopK(e.target.value)}
              placeholder="Default"
            />
          </label>

          <label className="checkbox-field">
            <input
              type="checkbox"
              checked={useLlmJudge}
              onChange={(e) => setUseLlmJudge(e.target.checked)}
            />
            <span>Use LLM Judge (if configured)</span>
          </label>

          <button
            type="submit"
            className="btn btn-primary"
            disabled={running || datasets.length === 0 || systems.length === 0}
          >
            <Play size={15} /> {running ? 'Running Benchmark…' : 'Execute Benchmark'}
          </button>
        </form>
      </section>

      <section className="card">
        <div className="card-header">
          <div>
            <h2>Saved Benchmark Runs</h2>
            <p>{runs.length} total executions</p>
          </div>
        </div>

        {loading ? (
          <SkeletonRows count={4} />
        ) : runs.length === 0 ? (
          <EmptyState
            icon={FlaskConical}
            title="No benchmark runs yet"
            description="Select a RAG system and dataset above to execute your first repeatable benchmark."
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
                  <th>QUESTIONS</th>
                  <th>CORRECTNESS</th>
                  <th>FAITHFULNESS</th>
                  <th>P50 / P95</th>
                  <th>FAILURES</th>
                  <th>CREATED</th>
                  <th className="align-right">ACTIONS</th>
                </tr>
              </thead>
              <tbody>
                {runs.map((r) => {
                  const sm = r.summary_metrics || {};
                  return (
                    <tr key={r.id}>
                      <td className="mono">#{r.id}</td>
                      <td><strong>{r.system_name}</strong></td>
                      <td>{r.dataset_name}</td>
                      <td>
                        <StatusPill status={r.status}>{r.status}</StatusPill>
                      </td>
                      <td className="mono">
                        {r.completed_questions}/{r.total_questions}
                      </td>
                      <td>{fmtPct(sm.avg_correctness)}</td>
                      <td>{fmtPct(sm.avg_faithfulness)}</td>
                      <td className="mono">
                        {fmtMs(sm.p50_latency_ms)} / {fmtMs(sm.p95_latency_ms)}
                      </td>
                      <td>
                        <span className={r.failed_questions > 0 ? 'text-danger' : 'text-success'}>
                          {r.failed_questions}
                        </span>
                      </td>
                      <td className="muted">{fmtDate(r.created_at)}</td>
                      <td className="align-right">
                        <div className="btn-row-end">
                          <button
                            className="btn btn-secondary btn-xs"
                            onClick={() => navigate(`/results/${r.id}`)}
                            title="Inspect results"
                          >
                            <Eye size={13} /> Results
                          </button>
                          <button
                            className="icon-button"
                            onClick={() => handleRerun(r)}
                            disabled={running}
                            title="Re-run benchmark"
                            aria-label="Re-run benchmark"
                          >
                            <RotateCw size={14} />
                          </button>
                          <button
                            className="icon-button danger-hover"
                            onClick={() => setDeleteTarget(r)}
                            title="Delete run"
                            aria-label="Delete run"
                          >
                            <Trash2 size={14} />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <ConfirmModal
        open={Boolean(deleteTarget)}
        title="Delete Benchmark Run?"
        description={`Delete Benchmark #${deleteTarget?.id} (${deleteTarget?.system_name} on ${deleteTarget?.dataset_name}) and its question results?`}
        confirmLabel="Delete Run"
        busy={deleting}
        onCancel={() => setDeleteTarget(null)}
        onConfirm={confirmDelete}
      />
    </div>
  );
}
