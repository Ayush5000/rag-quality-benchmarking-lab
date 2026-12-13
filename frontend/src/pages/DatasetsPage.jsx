import { useEffect, useRef, useState } from 'react';
import {
  Database,
  FileJson,
  Plus,
  Sparkles,
  Trash2,
  UploadCloud,
  X,
} from 'lucide-react';
import {
  addDatasetQuestion,
  createDataset,
  deleteDataset,
  deleteDatasetQuestion,
  getDatasetDetail,
  getDatasets,
  importDatasetFile,
  loadSampleDataset,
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
import { fmtDate } from '../utils/format';

export default function DatasetsPage() {
  const { pushToast } = useToast();
  const [datasets, setDatasets] = useState([]);
  const [selectedDataset, setSelectedDataset] = useState(null);
  const [questions, setQuestions] = useState([]);
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [error, setError] = useState('');
  const [importReport, setImportReport] = useState(null);

  // Create dataset modal
  const [createOpen, setCreateOpen] = useState(false);
  const [newName, setNewName] = useState('');
  const [newDesc, setNewDesc] = useState('');

  // Import CSV/JSON modal
  const [importOpen, setImportOpen] = useState(false);
  const [importName, setImportName] = useState('');
  const [importDesc, setImportDesc] = useState('');
  const [importFile, setImportFile] = useState(null);
  const [importing, setImporting] = useState(false);
  const fileRef = useRef(null);

  // Add question form
  const [qOpen, setQOpen] = useState(false);
  const [qText, setQText] = useState('');
  const [expAnswer, setExpAnswer] = useState('');
  const [refContexts, setRefContexts] = useState('');
  const [relDocs, setRelDocs] = useState('');
  const [relChunks, setRelChunks] = useState('');

  const [deleteTarget, setDeleteTarget] = useState(null);
  const [deleting, setDeleting] = useState(false);

  async function loadList(selectId = null) {
    setLoading(true);
    try {
      const data = await getDatasets();
      const list = data.datasets || [];
      setDatasets(list);
      const targetId = selectId || selectedDataset?.id || list[0]?.id;
      if (targetId && list.some((d) => d.id === targetId)) {
        await loadDetail(targetId);
      } else {
        setSelectedDataset(null);
        setQuestions([]);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function loadDetail(id) {
    setDetailLoading(true);
    try {
      const data = await getDatasetDetail(id);
      setSelectedDataset(data.dataset);
      setQuestions(data.questions || []);
    } catch (err) {
      pushToast(err.message, 'error');
    } finally {
      setDetailLoading(false);
    }
  }

  useEffect(() => {
    let active = true;
    getDatasets()
      .then(async (data) => {
        if (!active) return;
        const list = data.datasets || [];
        setDatasets(list);
        if (list.length) {
          const detail = await getDatasetDetail(list[0].id);
          if (active) {
            setSelectedDataset(detail.dataset);
            setQuestions(detail.questions || []);
          }
        }
      })
      .catch((err) => active && setError(err.message))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, []);

  async function handleCreateDataset(e) {
    e.preventDefault();
    try {
      const res = await createDataset({ name: newName, description: newDesc });
      pushToast(`Dataset "${res.dataset.name}" created`, 'success');
      setCreateOpen(false);
      setNewName('');
      setNewDesc('');
      await loadList(res.dataset.id);
    } catch (err) {
      pushToast(err.message, 'error');
    }
  }

  async function handleImport(e) {
    e.preventDefault();
    if (!importFile) {
      pushToast('Select a CSV or JSON file first.', 'error');
      return;
    }
    setImporting(true);
    setImportReport(null);
    setError('');
    try {
      const res = await importDatasetFile({
        file: importFile,
        name: importName,
        description: importDesc,
      });
      setImportReport(res);
      pushToast(`Imported ${res.imported_count} questions`, 'success');
      setImportOpen(false);
      setImportName('');
      setImportDesc('');
      setImportFile(null);
      if (fileRef.current) fileRef.current.value = '';
      await loadList(res.dataset.id);
    } catch (err) {
      if (err.details?.errors) {
        setImportReport({ rejected_count: err.details.errors.length, row_errors: err.details.errors });
      }
      pushToast(err.message, 'error');
    } finally {
      setImporting(false);
    }
  }

  async function handleAddQuestion(e) {
    e.preventDefault();
    if (!selectedDataset) return;
    const chunkIds = relChunks.trim()
      ? relChunks.split(',').map((s) => Number(s.trim()))
      : [];
    if (chunkIds.some((n) => !Number.isInteger(n) || n < 0)) {
      pushToast('Relevant chunk IDs must be comma-separated non-negative integers.', 'error');
      return;
    }
    const contextsList = refContexts
      .split('\n')
      .map((l) => l.trim())
      .filter(Boolean);
    const docsList = relDocs
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean);

    try {
      await addDatasetQuestion(selectedDataset.id, {
        question: qText,
        expected_answer: expAnswer || null,
        reference_contexts: contextsList,
        relevant_doc_ids: docsList,
        relevant_chunk_ids: chunkIds,
      });
      pushToast('Question added', 'success');
      setQOpen(false);
      setQText('');
      setExpAnswer('');
      setRefContexts('');
      setRelDocs('');
      setRelChunks('');
      await loadList(selectedDataset.id);
    } catch (err) {
      pushToast(err.message, 'error');
    }
  }

  async function handleDeleteQuestion(qid) {
    if (!selectedDataset) return;
    try {
      await deleteDatasetQuestion(selectedDataset.id, qid);
      pushToast('Question removed', 'success');
      await loadList(selectedDataset.id);
    } catch (err) {
      pushToast(err.message, 'error');
    }
  }

  async function handleLoadSample() {
    setImporting(true);
    try {
      const res = await loadSampleDataset();
      pushToast(`Loaded sample dataset (${res.imported_count} questions)`, 'success');
      await loadList(res.dataset.id);
    } catch (err) {
      pushToast(err.message, 'error');
    } finally {
      setImporting(false);
    }
  }

  async function confirmDeleteDataset() {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      await deleteDataset(deleteTarget.id);
      pushToast(`Deleted dataset "${deleteTarget.name}"`, 'success');
      setDeleteTarget(null);
      await loadList();
    } catch (err) {
      pushToast(err.message, 'error');
    } finally {
      setDeleting(false);
    }
  }

  return (
    <div className="page-stack">
      <PageHeader
        eyebrow="BENCHMARK SUITES"
        title="Datasets"
        description="Build or import CSV/JSON benchmark datasets with expected answers, reference contexts, and ground-truth document/chunk IDs."
        actions={
          <>
            <button className="btn btn-secondary" onClick={handleLoadSample} disabled={importing}>
              <Sparkles size={15} /> Load Sample Dataset
            </button>
            <button className="btn btn-secondary" onClick={() => setImportOpen(true)}>
              <UploadCloud size={15} /> Import CSV / JSON
            </button>
            <button className="btn btn-primary" onClick={() => setCreateOpen(true)}>
              <Plus size={15} /> New Dataset
            </button>
          </>
        }
      />

      <Banner message={error} onClose={() => setError('')} />

      {importReport && importReport.row_errors?.length > 0 && (
        <section className="card">
          <div className="card-header">
            <div>
              <h2>Import Validation Report</h2>
              <p>{importReport.rejected_count} invalid rows were skipped with reasons below</p>
            </div>
            <button className="icon-button" onClick={() => setImportReport(null)}>
              <X size={16} />
            </button>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>ROW</th>
                  <th>FIELD</th>
                  <th>ERROR</th>
                </tr>
              </thead>
              <tbody>
                {importReport.row_errors.map((e, i) => (
                  <tr key={i}>
                    <td className="mono">#{e.row}</td>
                    <td className="mono">{e.field}</td>
                    <td className="text-danger">{e.error}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      <div className="datasets-layout">
        <aside className="card">
          <div className="card-header">
            <div>
              <h2>Your Datasets</h2>
              <p>{datasets.length} benchmark suites</p>
            </div>
          </div>
          {loading ? (
            <SkeletonRows count={4} />
          ) : datasets.length === 0 ? (
            <EmptyState
              icon={Database}
              title="No datasets yet"
              description="Create a dataset manually, import a CSV/JSON file, or load the 10-question ShopEase benchmark."
              action={
                <button className="btn btn-primary btn-sm" onClick={handleLoadSample} disabled={importing}>
                  <Sparkles size={14} /> Load Sample Dataset
                </button>
              }
            />
          ) : (
            <div className="session-list">
              {datasets.map((ds) => (
                <div
                  key={ds.id}
                  className={`session-item ${selectedDataset?.id === ds.id ? 'active' : ''}`}
                  onClick={() => loadDetail(ds.id)}
                >
                  <div className="ds-item-meta">
                    <div className="session-item-title">{ds.name}</div>
                    <div className="muted-xs">
                      {ds.question_count} questions · {ds.source_type.toUpperCase()}
                    </div>
                  </div>
                  <button
                    type="button"
                    className="icon-button danger-hover"
                    onClick={(e) => {
                      e.stopPropagation();
                      setDeleteTarget(ds);
                    }}
                    aria-label={`Delete ${ds.name}`}
                  >
                    <Trash2 size={14} />
                  </button>
                </div>
              ))}
            </div>
          )}
        </aside>

        <section className="card">
          {!selectedDataset ? (
            <EmptyState
              icon={FileJson}
              title="Select or create a dataset"
              description="Inspect questions, expected answers, and reference contexts here."
            />
          ) : (
            <>
              <div className="card-header">
                <div>
                  <h2>{selectedDataset.name}</h2>
                  <p>
                    {selectedDataset.description || 'No description'} · Created {fmtDate(selectedDataset.created_at)}
                  </p>
                </div>
                <button className="btn btn-primary btn-sm" onClick={() => setQOpen(true)}>
                  <Plus size={14} /> Add Question
                </button>
              </div>

              {detailLoading ? (
                <SkeletonRows count={4} />
              ) : questions.length === 0 ? (
                <EmptyState
                  icon={Plus}
                  title="Dataset has no questions"
                  description="Add test questions with expected answers and reference contexts."
                  action={
                    <button className="btn btn-primary btn-sm" onClick={() => setQOpen(true)}>
                      Add First Question
                    </button>
                  }
                />
              ) : (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>#</th>
                        <th>QUESTION</th>
                        <th>EXPECTED ANSWER</th>
                        <th>GROUND TRUTH</th>
                        <th className="align-right">ACTION</th>
                      </tr>
                    </thead>
                    <tbody>
                      {questions.map((q, idx) => (
                        <tr key={q.id}>
                          <td className="mono">{idx + 1}</td>
                          <td className="wrap-cell">{q.question}</td>
                          <td className="wrap-cell muted">{q.expected_answer || '—'}</td>
                          <td>
                            <div className="tag-row">
                              {q.reference_contexts?.length > 0 && (
                                <StatusPill status="neutral">{q.reference_contexts.length} ctx</StatusPill>
                              )}
                              {q.relevant_doc_ids?.length > 0 && (
                                <StatusPill status="info">{q.relevant_doc_ids.length} docs</StatusPill>
                              )}
                              {q.relevant_chunk_ids?.length > 0 && (
                                <StatusPill status="info">chunks {q.relevant_chunk_ids.join(',')}</StatusPill>
                              )}
                            </div>
                          </td>
                          <td className="align-right">
                            <button
                              className="icon-button danger-hover"
                              onClick={() => handleDeleteQuestion(q.id)}
                              aria-label="Delete question"
                            >
                              <Trash2 size={14} />
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </>
          )}
        </section>
      </div>

      {createOpen && (
        <div className="modal-backdrop" onMouseDown={(e) => e.target === e.currentTarget && setCreateOpen(false)}>
          <section className="modal-card">
            <div className="modal-header">
              <h2>New Benchmark Dataset</h2>
              <button className="icon-button" onClick={() => setCreateOpen(false)}>
                <X size={18} />
              </button>
            </div>
            <form className="modal-body form-grid" onSubmit={handleCreateDataset}>
              <label className="field">
                <span>Dataset Name *</span>
                <input
                  required
                  value={newName}
                  onChange={(e) => setNewName(e.target.value)}
                  placeholder="e.g. Support Policy QA v1"
                />
              </label>
              <label className="field">
                <span>Description</span>
                <textarea
                  rows={3}
                  value={newDesc}
                  onChange={(e) => setNewDesc(e.target.value)}
                  placeholder="Scope, domain, and evaluation goals"
                />
              </label>
              <div className="modal-footer">
                <button type="button" className="btn btn-secondary" onClick={() => setCreateOpen(false)}>
                  Cancel
                </button>
                <button type="submit" className="btn btn-primary">
                  Create Dataset
                </button>
              </div>
            </form>
          </section>
        </div>
      )}

      {importOpen && (
        <div className="modal-backdrop" onMouseDown={(e) => e.target === e.currentTarget && setImportOpen(false)}>
          <section className="modal-card">
            <div className="modal-header">
              <h2>Import CSV / JSON Dataset</h2>
              <button className="icon-button" onClick={() => setImportOpen(false)}>
                <X size={18} />
              </button>
            </div>
            <form className="modal-body form-grid" onSubmit={handleImport}>
              <label className="field">
                <span>Dataset Name *</span>
                <input
                  required
                  value={importName}
                  onChange={(e) => setImportName(e.target.value)}
                  placeholder="e.g. Refund Policy Benchmark"
                />
              </label>
              <label className="field">
                <span>Description</span>
                <input
                  value={importDesc}
                  onChange={(e) => setImportDesc(e.target.value)}
                  placeholder="Optional notes"
                />
              </label>
              <label className="field">
                <span>Dataset File (.json or .csv) *</span>
                <input
                  ref={fileRef}
                  type="file"
                  accept=".json,.csv"
                  required
                  onChange={(e) => {
                    const f = e.target.files?.[0] || null;
                    setImportFile(f);
                    if (f && !importName) {
                      setImportName(f.name.replace(/\.(json|csv)$/i, ''));
                    }
                  }}
                />
              </label>
              <div className="code-box">
                <span className="code-label">Supported JSON / CSV columns</span>
                <pre>{`question, expected_answer, reference_contexts, relevant_doc_ids, relevant_chunk_ids`}</pre>
              </div>
              <div className="modal-footer">
                <button type="button" className="btn btn-secondary" onClick={() => setImportOpen(false)}>
                  Cancel
                </button>
                <button type="submit" className="btn btn-primary" disabled={importing}>
                  {importing ? 'Importing…' : 'Import Dataset'}
                </button>
              </div>
            </form>
          </section>
        </div>
      )}

      {qOpen && (
        <div className="modal-backdrop" onMouseDown={(e) => e.target === e.currentTarget && setQOpen(false)}>
          <section className="modal-card">
            <div className="modal-header">
              <h2>Add Benchmark Question</h2>
              <button className="icon-button" onClick={() => setQOpen(false)}>
                <X size={18} />
              </button>
            </div>
            <form className="modal-body form-grid" onSubmit={handleAddQuestion}>
              <label className="field">
                <span>Question *</span>
                <textarea
                  required
                  rows={3}
                  value={qText}
                  onChange={(e) => setQText(e.target.value)}
                  placeholder="What is the refund eligibility period?"
                />
              </label>
              <label className="field">
                <span>Expected Answer (optional)</span>
                <textarea
                  rows={2}
                  value={expAnswer}
                  onChange={(e) => setExpAnswer(e.target.value)}
                  placeholder="Customers can request a refund within 7 days of delivery."
                />
              </label>
              <label className="field">
                <span>Reference Contexts (one per line, optional)</span>
                <textarea
                  rows={3}
                  value={refContexts}
                  onChange={(e) => setRefContexts(e.target.value)}
                  placeholder="Customers can request a refund within 7 days of delivery."
                />
              </label>
              <div className="grid-2">
                <label className="field">
                  <span>Relevant Doc IDs (comma-separated)</span>
                  <input
                    value={relDocs}
                    onChange={(e) => setRelDocs(e.target.value)}
                    placeholder="refund_policy.pdf"
                  />
                </label>
                <label className="field">
                  <span>Relevant Chunk IDs (comma-separated)</span>
                  <input
                    value={relChunks}
                    onChange={(e) => setRelChunks(e.target.value)}
                    placeholder="0, 1"
                  />
                </label>
              </div>
              <div className="modal-footer">
                <button type="button" className="btn btn-secondary" onClick={() => setQOpen(false)}>
                  Cancel
                </button>
                <button type="submit" className="btn btn-primary">
                  Save Question
                </button>
              </div>
            </form>
          </section>
        </div>
      )}

      <ConfirmModal
        open={Boolean(deleteTarget)}
        title="Delete Dataset?"
        description={`Permanently remove "${deleteTarget?.name}" and its ${deleteTarget?.question_count || 0} questions?`}
        confirmLabel="Delete Dataset"
        busy={deleting}
        onCancel={() => setDeleteTarget(null)}
        onConfirm={confirmDeleteDataset}
      />
    </div>
  );
}
