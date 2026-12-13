import { useEffect, useState } from 'react';
import { Download, FileSpreadsheet, FileText } from 'lucide-react';
import { downloadBenchmarkReport, getReportsList } from '../services/api';
import { useToast } from '../context/toastState';
import {
  Banner,
  EmptyState,
  PageHeader,
  SkeletonRows,
  StatusPill,
} from '../components/UI';
import { fmtDate } from '../utils/format';

export default function ReportsPage() {
  const { pushToast } = useToast();
  const [runs, setRuns] = useState([]);
  const [history, setHistory] = useState([]);
  const [selectedRunId, setSelectedRunId] = useState('');
  const [loading, setLoading] = useState(true);
  const [downloading, setDownloading] = useState('');
  const [error, setError] = useState('');

  async function load() {
    setLoading(true);
    try {
      const data = await getReportsList();
      const bRuns = data.benchmark_runs || [];
      setRuns(bRuns);
      setHistory(data.export_history || []);
      if (bRuns.length && !selectedRunId) {
        setSelectedRunId(String(bRuns[0].id));
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    let active = true;
    getReportsList()
      .then((data) => {
        if (!active) return;
        const bRuns = data.benchmark_runs || [];
        setRuns(bRuns);
        setHistory(data.export_history || []);
        if (bRuns.length) setSelectedRunId(String(bRuns[0].id));
      })
      .catch((err) => active && setError(err.message))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, []);

  async function handleExport(format) {
    if (!selectedRunId) return;
    setDownloading(format);
    try {
      const blob = await downloadBenchmarkReport(selectedRunId, format);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `benchmark-report-${selectedRunId}.${format}`;
      a.click();
      URL.revokeObjectURL(url);
      pushToast(`Downloaded ${format.toUpperCase()} report`, 'success');
      await load();
    } catch (err) {
      pushToast(err.message, 'error');
    } finally {
      setDownloading('');
    }
  }

  return (
    <div className="page-stack">
      <PageHeader
        eyebrow="EXPORT CENTER"
        title="Reports"
        description="Generate verifiable CSV, JSON, and formatted PDF reports directly from saved benchmark evaluation runs."
      />

      <Banner message={error} onClose={() => setError('')} />

      <div className="grid-2">
        <section className="card">
          <div className="card-header">
            <div>
              <h2>Export Benchmark Report</h2>
              <p>Includes dataset info, RAG system configuration, summary metrics, failed questions, and methodology disclosures</p>
            </div>
          </div>

          {loading ? (
            <SkeletonRows count={3} />
          ) : runs.length === 0 ? (
            <EmptyState
              icon={FileSpreadsheet}
              title="No benchmark runs available"
              description="Run a benchmark first to export CSV, JSON, or PDF evaluation reports."
            />
          ) : (
            <div className="stack-md">
              <label className="field">
                <span>Select Benchmark Run</span>
                <select value={selectedRunId} onChange={(e) => setSelectedRunId(e.target.value)}>
                  {runs.map((r) => (
                    <option key={r.id} value={r.id}>
                      Run #{r.id} · {r.system_name} on {r.dataset_name} ({r.total_questions} Qs)
                    </option>
                  ))}
                </select>
              </label>

              <div className="btn-row">
                <button
                  className="btn btn-secondary"
                  onClick={() => handleExport('csv')}
                  disabled={!selectedRunId || Boolean(downloading)}
                >
                  <Download size={15} /> {downloading === 'csv' ? 'Generating…' : 'Export CSV'}
                </button>
                <button
                  className="btn btn-secondary"
                  onClick={() => handleExport('json')}
                  disabled={!selectedRunId || Boolean(downloading)}
                >
                  <Download size={15} /> {downloading === 'json' ? 'Generating…' : 'Export Detailed JSON'}
                </button>
                <button
                  className="btn btn-primary"
                  onClick={() => handleExport('pdf')}
                  disabled={!selectedRunId || Boolean(downloading)}
                >
                  <FileText size={15} /> {downloading === 'pdf' ? 'Rendering PDF…' : 'Download PDF Report'}
                </button>
              </div>
            </div>
          )}
        </section>

        <section className="card">
          <div className="card-header">
            <div>
              <h2>Recent Export Audit</h2>
              <p>Reports generated in this workspace</p>
            </div>
          </div>
          {history.length === 0 ? (
            <EmptyState
              icon={FileText}
              title="No exports yet"
              description="Downloaded CSV, JSON, and PDF reports will be logged here."
            />
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>REPORT</th>
                    <th>FORMAT</th>
                    <th>GENERATED</th>
                  </tr>
                </thead>
                <tbody>
                  {history.map((h) => (
                    <tr key={h.id}>
                      <td>{h.title}</td>
                      <td>
                        <StatusPill status="info">{h.format.toUpperCase()}</StatusPill>
                      </td>
                      <td className="muted">{fmtDate(h.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
