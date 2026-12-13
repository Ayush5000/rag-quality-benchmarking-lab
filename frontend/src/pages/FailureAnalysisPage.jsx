import { useEffect, useState } from 'react';
import { AlertOctagon, Search } from 'lucide-react';
import { useSearchParams } from 'react-router-dom';
import { getFailures, getRagSystems } from '../services/api';
import {
  Banner,
  EmptyState,
  PageHeader,
  SkeletonRows,
  StatusPill,
} from '../components/UI';
import { fmtDate, fmtMs, fmtPct } from '../utils/format';

const ALL_CATEGORIES = [
  'incorrect_answer',
  'hallucinated_information',
  'missing_information',
  'irrelevant_context',
  'retrieval_failure',
  'unsupported_answer',
  'citation_mismatch',
  'api_timeout',
  'invalid_api_response',
];

export default function FailureAnalysisPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [failures, setFailures] = useState([]);
  const [categoryCounts, setCategoryCounts] = useState({});
  const [systems, setSystems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [selected, setSelected] = useState(null);

  const [categoryFilter, setCategoryFilter] = useState(searchParams.get('category') || '');
  const [systemFilter, setSystemFilter] = useState(searchParams.get('rag_system_id') || '');
  const [methodFilter, setMethodFilter] = useState('');
  const [search, setSearch] = useState('');

  useEffect(() => {
    let active = true;
    Promise.all([
      getFailures({
        category: categoryFilter || undefined,
        rag_system_id: systemFilter || undefined,
        classification_method: methodFilter || undefined,
        benchmark_run_id: searchParams.get('benchmark_run_id') || undefined,
      }),
      getRagSystems(),
    ])
      .then(([failRes, sysRes]) => {
        if (!active) return;
        const list = failRes.failures || [];
        setFailures(list);
        setCategoryCounts(failRes.category_counts || {});
        setSystems(sysRes.systems || []);
        setSelected(list[0] || null);
      })
      .catch((err) => active && setError(err.message))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, [categoryFilter, systemFilter, methodFilter, searchParams]);

  const filtered = failures.filter((f) => {
    if (!search.trim()) return true;
    const q = search.toLowerCase();
    return (
      f.question.toLowerCase().includes(q) ||
      f.reason.toLowerCase().includes(q) ||
      (f.actual_answer || '').toLowerCase().includes(q)
    );
  });

  return (
    <div className="page-stack">
      <PageHeader
        eyebrow="DIAGNOSTICS & ROOT CAUSE"
        title="Failure Analysis"
        description="Inspect categorized failures across benchmark runs with retrieved context, expected answers, and deterministic vs heuristic evidence."
        actions={
          searchParams.get('benchmark_run_id') && (
            <button
              className="btn btn-secondary btn-sm"
              onClick={() => setSearchParams({})}
            >
              Clear Run Filter
            </button>
          )
        }
      />

      <Banner message={error} onClose={() => setError('')} />

      <div className="category-chip-bar">
        <button
          type="button"
          className={`chip-toggle ${categoryFilter === '' ? 'selected' : ''}`}
          onClick={() => setCategoryFilter('')}
        >
          All ({Object.values(categoryCounts).reduce((a, b) => a + b, 0)})
        </button>
        {ALL_CATEGORIES.map((cat) => (
          <button
            key={cat}
            type="button"
            className={`chip-toggle ${categoryFilter === cat ? 'selected' : ''}`}
            onClick={() => setCategoryFilter(cat === categoryFilter ? '' : cat)}
          >
            {cat.replaceAll('_', ' ')} ({categoryCounts[cat] || 0})
          </button>
        ))}
      </div>

      <section className="card toolbar-card">
        <div className="search-box">
          <Search size={15} />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search failing questions, answers, or reasons…"
          />
        </div>
        <div className="btn-row">
          <select value={systemFilter} onChange={(e) => setSystemFilter(e.target.value)}>
            <option value="">All RAG systems</option>
            {systems.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </select>
          <select value={methodFilter} onChange={(e) => setMethodFilter(e.target.value)}>
            <option value="">All classification methods</option>
            <option value="deterministic">Deterministic</option>
            <option value="heuristic">Heuristic</option>
            <option value="api_error">API Error</option>
          </select>
        </div>
      </section>

      {loading ? (
        <section className="card">
          <SkeletonRows count={4} />
        </section>
      ) : filtered.length === 0 ? (
        <section className="card">
          <EmptyState
            icon={AlertOctagon}
            title="No matching failure records"
            description="Run benchmarks against your RAG systems to detect and inspect hallucinations, retrieval failures, missing info, or API errors."
          />
        </section>
      ) : (
        <div className="failure-split">
          <section className="card failure-list-panel">
            <div className="compact-list">
              {filtered.map((f) => (
                <button
                  key={f.id}
                  type="button"
                  className={`compact-list-item ${selected?.id === f.id ? 'active' : ''}`}
                  onClick={() => setSelected(f)}
                >
                  <div className="compact-item-top">
                    <StatusPill status={f.severity}>{f.category.replaceAll('_', ' ')}</StatusPill>
                    <StatusPill status="neutral">{f.classification_method}</StatusPill>
                  </div>
                  <div className="compact-item-title">{f.question}</div>
                  <div className="compact-item-sub">
                    {f.system_name} · Run #{f.benchmark_run_id} · {fmtDate(f.created_at)}
                  </div>
                </button>
              ))}
            </div>
          </section>

          <section className="card failure-detail-panel">
            {selected ? (
              <div className="stack-md">
                <div className="card-header">
                  <div>
                    <div className="btn-row">
                      <StatusPill status={selected.severity}>
                        {selected.category.replaceAll('_', ' ')}
                      </StatusPill>
                      <StatusPill status="neutral">
                        Method: {selected.classification_method}
                      </StatusPill>
                    </div>
                    <h2 style={{ marginTop: 8 }}>{selected.question}</h2>
                    <p>
                      {selected.system_name} · {selected.dataset_name} · Run #{selected.benchmark_run_id} ·{' '}
                      {fmtMs(selected.latency_ms)}
                    </p>
                  </div>
                </div>

                <Banner
                  type={selected.severity === 'critical' ? 'error' : 'info'}
                  message={selected.reason}
                />

                <div className="grid-2">
                  <div className="code-box">
                    <span className="code-label">Expected Answer</span>
                    <p>{selected.expected_answer || 'Not provided in dataset'}</p>
                  </div>
                  <div className="code-box">
                    <span className="code-label">Actual Chatbot Response</span>
                    <p>{selected.actual_answer || selected.error_message || 'No response'}</p>
                  </div>
                </div>

                <div className="metrics-strip">
                  <div className="metric-box">
                    <span>Correctness</span>
                    <strong>{fmtPct(selected.metrics?.answer_correctness)}</strong>
                  </div>
                  <div className="metric-box">
                    <span>Faithfulness (est.)</span>
                    <strong>{fmtPct(selected.metrics?.faithfulness?.score)}</strong>
                  </div>
                  <div className="metric-box">
                    <span>Hallucination Risk</span>
                    <strong>{fmtPct(selected.metrics?.hallucination_risk)}</strong>
                  </div>
                  <div className="metric-box">
                    <span>Retrieval Recall@K</span>
                    <strong>{fmtPct(selected.metrics?.retrieval?.recall_at_k)}</strong>
                  </div>
                </div>

                {selected.metrics?.source_verification?.message && (
                  <Banner type="info" message={selected.metrics.source_verification.message} />
                )}

                <div className="code-box">
                  <span className="code-label">
                    Retrieved Contexts ({selected.retrieved_contexts?.length || 0})
                  </span>
                  {selected.retrieved_contexts?.length ? (
                    <pre>{JSON.stringify(selected.retrieved_contexts, null, 2)}</pre>
                  ) : (
                    <p className="muted-xs">No retrieved contexts returned by this system.</p>
                  )}
                </div>

                {selected.evidence && Object.keys(selected.evidence).length > 0 && (
                  <div className="code-box">
                    <span className="code-label">Classification Evidence</span>
                    <pre>{JSON.stringify(selected.evidence, null, 2)}</pre>
                  </div>
                )}
              </div>
            ) : null}
          </section>
        </div>
      )}
    </div>
  );
}
