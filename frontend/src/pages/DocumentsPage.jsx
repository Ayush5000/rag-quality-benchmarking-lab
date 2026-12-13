import { useEffect, useMemo, useRef, useState } from 'react';
import { Eye, FileText, Search, ShieldCheck, Sparkles, Trash2, UploadCloud, X } from 'lucide-react';
import { deleteDocument, getDocumentChunks, getDocuments, loadSampleDocuments, uploadDocument } from '../services/api';
import { useToast } from '../context/toastState';
import {
  Banner,
  ConfirmModal,
  EmptyState,
  PageHeader,
  SkeletonRows,
} from '../components/UI';
import { fmtDate } from '../utils/format';

export default function DocumentsPage() {
  const { pushToast } = useToast();
  const [documents, setDocuments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState('');
  const [search, setSearch] = useState('');
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [deleting, setDeleting] = useState(false);
  const [chunkModalDoc, setChunkModalDoc] = useState(null);
  const [chunks, setChunks] = useState([]);
  const [loadingChunks, setLoadingChunks] = useState(false);
  const fileRef = useRef(null);

  async function load() {
    setLoading(true);
    setError('');
    try {
      const data = await getDocuments();
      setDocuments(data.documents || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    let active = true;
    getDocuments()
      .then((data) => active && setDocuments(data.documents || []))
      .catch((err) => active && setError(err.message))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, []);

  async function handleFiles(fileList) {
    const files = Array.from(fileList || []);
    if (!files.length) return;
    setUploading(true);
    setError('');
    let okCount = 0;
    let totalChunks = 0;
    try {
      for (const file of files) {
        if (!/\.(pdf|txt)$/i.test(file.name)) {
          pushToast(`Skipped "${file.name}": only PDF and TXT supported.`, 'error');
          continue;
        }
        if (file.size > 10 * 1024 * 1024) {
          pushToast(`Skipped "${file.name}": exceeds 10 MB limit.`, 'error');
          continue;
        }
        const res = await uploadDocument(file);
        okCount += 1;
        totalChunks += res.total_chunks || 0;
      }
      if (okCount > 0) {
        pushToast(`Indexed ${okCount} document(s) · ${totalChunks} chunks created`, 'success');
        await load();
      }
    } catch (err) {
      setError(err.message);
      pushToast(err.message, 'error');
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = '';
    }
  }

  async function handleLoadSamples() {
    setUploading(true);
    setError('');
    try {
      const res = await loadSampleDocuments();
      pushToast(`Loaded ${res.loaded_count} ShopEase sample documents`, 'success');
      await load();
    } catch (err) {
      setError(err.message);
      pushToast(err.message, 'error');
    } finally {
      setUploading(false);
    }
  }

  async function inspectChunks(doc) {
    setChunkModalDoc(doc);
    setLoadingChunks(true);
    try {
      const res = await getDocumentChunks(doc.id);
      setChunks(res.chunks || []);
    } catch (err) {
      pushToast(err.message, 'error');
    } finally {
      setLoadingChunks(false);
    }
  }

  async function confirmDelete() {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      await deleteDocument(deleteTarget.id);
      pushToast(`Deleted "${deleteTarget.filename}"`, 'success');
      setDeleteTarget(null);
      await load();
    } catch (err) {
      pushToast(err.message, 'error');
    } finally {
      setDeleting(false);
    }
  }

  const filtered = useMemo(
    () => documents.filter((d) => d.filename.toLowerCase().includes(search.toLowerCase())),
    [documents, search]
  );

  return (
    <div className="page-stack">
      <PageHeader
        eyebrow="KNOWLEDGE BASE (BUILT-IN LOCAL RAG)"
        title="Documents"
        description="Upload UTF-8 TXT or text-based PDF files to index chunks for the built-in local TF-IDF RAG baseline."
        actions={
          <>
            <input
              ref={fileRef}
              className="visually-hidden"
              type="file"
              accept=".pdf,.txt"
              multiple
              onChange={(e) => handleFiles(e.target.files)}
            />
            <button className="btn btn-secondary" onClick={handleLoadSamples} disabled={uploading}>
              <Sparkles size={15} /> Load Sample ShopEase Docs
            </button>
            <button className="btn btn-primary" onClick={() => fileRef.current?.click()} disabled={uploading}>
              <UploadCloud size={15} /> {uploading ? 'Processing…' : 'Upload Documents'}
            </button>
          </>
        }
      />

      <Banner message={error} onClose={() => setError('')} />

      <div className="info-banner">
        <ShieldCheck size={16} />
        <span>
          Documents are strictly isolated per user account, validated for PDF/TXT signatures, and chunked automatically for local baseline testing.
        </span>
      </div>

      <section className="card toolbar-card">
        <div className="search-box">
          <Search size={15} />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search documents by filename…"
          />
        </div>
        <span className="muted-xs">{documents.length} documents</span>
      </section>

      <section className="card">
        {loading ? (
          <SkeletonRows count={4} />
        ) : filtered.length === 0 ? (
          <EmptyState
            icon={FileText}
            title={search ? 'No matching documents' : 'Knowledge base is empty'}
            description={
              search
                ? 'Try a different filename query.'
                : 'Upload one or multiple PDF/TXT documents, or load the 5 bundled ShopEase policy docs.'
            }
            action={
              !search && (
                <div className="btn-row">
                  <button className="btn btn-secondary btn-sm" onClick={handleLoadSamples} disabled={uploading}>
                    <Sparkles size={14} /> Load Sample ShopEase Docs
                  </button>
                  <button className="btn btn-primary btn-sm" onClick={() => fileRef.current?.click()} disabled={uploading}>
                    <UploadCloud size={14} /> Upload Files
                  </button>
                </div>
              )
            }
          />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>FILENAME</th>
                  <th>CHARACTERS</th>
                  <th>CHUNKS</th>
                  <th>UPLOADED</th>
                  <th className="align-right">ACTIONS</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((doc) => (
                  <tr key={doc.id}>
                    <td><strong>{doc.filename}</strong></td>
                    <td className="mono">{Number(doc.characters_extracted).toLocaleString()}</td>
                    <td className="mono">{doc.total_chunks}</td>
                    <td className="muted">{fmtDate(doc.created_at)}</td>
                    <td className="align-right">
                      <div className="btn-row-end">
                        <button className="btn btn-secondary btn-xs" onClick={() => inspectChunks(doc)}>
                          <Eye size={13} /> Chunks
                        </button>
                        <button
                          className="icon-button danger-hover"
                          onClick={() => setDeleteTarget(doc)}
                          aria-label={`Delete ${doc.filename}`}
                        >
                          <Trash2 size={15} />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {chunkModalDoc && (
        <div className="modal-backdrop" onMouseDown={(e) => e.target === e.currentTarget && setChunkModalDoc(null)}>
          <section className="modal-card modal-lg">
            <div className="modal-header">
              <div>
                <h2>Chunks — {chunkModalDoc.filename}</h2>
                <p>Use these chunk indices as relevant_chunk_ids in benchmark datasets</p>
              </div>
              <button className="icon-button" onClick={() => setChunkModalDoc(null)}>
                <X size={18} />
              </button>
            </div>
            <div className="modal-body">
              {loadingChunks ? (
                <SkeletonRows count={4} />
              ) : (
                <div className="stack-sm">
                  {chunks.map((c) => (
                    <div key={c.id} className="context-card">
                      <div className="context-card-head">
                        <strong>
                          {c.page_number != null ? `Page ${c.page_number} · ` : ''}Chunk #{c.chunk_index}
                        </strong>
                        <span className="mono-xs muted">{c.word_count} words</span>
                      </div>
                      <p>{c.text}</p>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </section>
        </div>
      )}

      <ConfirmModal
        open={Boolean(deleteTarget)}
        title="Delete Document?"
        description={`Permanently delete "${deleteTarget?.filename}" and its indexed text chunks?`}
        confirmLabel="Delete Document"
        busy={deleting}
        onCancel={() => setDeleteTarget(null)}
        onConfirm={confirmDelete}
      />
    </div>
  );
}
