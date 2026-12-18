import React, { useState, useEffect, useRef } from 'react';
import {
  Upload,
  Trash2,
  FileText,
  CheckCircle,
  AlertTriangle,
  RefreshCw,
  Network,
  Eye,
  X,
  Clock,
} from 'lucide-react';
import {
  getDocumentsApi,
  getDocumentDetailApi,
  uploadDocumentApi,
  deleteDocumentApi,
  reprocessDocumentApi,
  getKnowledgeGraphApi,
  DocumentItem,
  DocumentDetail,
  GraphData,
} from '../api/client';

interface DocumentManagerProps {
  token: string;
  role: string;
}

export const DocumentManager: React.FC<DocumentManagerProps> = ({ token, role }) => {
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [graph, setGraph] = useState<GraphData | null>(null);
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [department, setDepartment] = useState('engineering');
  const [confidentiality, setConfidentiality] = useState('internal');
  const [message, setMessage] = useState<{ type: 'success' | 'error'; text: string } | null>(null);
  const [viewingDoc, setViewingDoc] = useState<DocumentDetail | null>(null);
  const [loadingView, setLoadingView] = useState(false);
  const [reprocessingId, setReprocessingId] = useState<string | null>(null);
  const [docSearch, setDocSearch] = useState<string>('');

  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const loadDocuments = async () => {
    if (!token) return;
    setLoading(true);
    try {
      const [data, graphData] = await Promise.all([
        getDocumentsApi(token),
        getKnowledgeGraphApi(token).catch(() => null),
      ]);
      setDocuments(data);
      setGraph(graphData);
    } catch (err: any) {
      setMessage({ type: 'error', text: err?.message || 'Failed to load documents' });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadDocuments();
  }, [token]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && viewingDoc) setViewingDoc(null);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [viewingDoc]);

  const handleUploadButtonClick = () => {
    setMessage(null);
    fileInputRef.current?.click();
  };

  const handleFileChosen = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;

    setUploading(true);
    setMessage(null);
    try {
      const res = await uploadDocumentApi(file, department, confidentiality, token);
      setMessage({
        type: 'success',
        text: `Uploaded "${res.filename}" (${res.file_type.toUpperCase()}) — ${res.chunks} chunks indexed (${res.processing_status}).`,
      });
      await loadDocuments();
    } catch (err: any) {
      setMessage({ type: 'error', text: err.message || 'Upload failed' });
    } finally {
      setUploading(false);
    }
  };

  const handleViewDocument = async (id: string) => {
    setLoadingView(true);
    try {
      const detail = await getDocumentDetailApi(id, token);
      setViewingDoc(detail);
    } catch (err: any) {
      setMessage({ type: 'error', text: err.message || 'Failed to load document' });
    } finally {
      setLoadingView(false);
    }
  };

  const handleDelete = async (id: string, filename: string) => {
    if (!confirm(`Are you sure you want to delete "${filename}" from the knowledge engine?`)) return;
    try {
      await deleteDocumentApi(id, token);
      setMessage({ type: 'success', text: `Deleted "${filename}" from storage and vector/BM25 indexes.` });
      if (viewingDoc?.id === id) setViewingDoc(null);
      await loadDocuments();
    } catch (err: any) {
      setMessage({ type: 'error', text: `Delete failed: ${err.message}` });
    }
  };

  const handleReprocess = async (id: string, filename: string) => {
    setMessage(null);
    setReprocessingId(id);
    try {
      const res = await reprocessDocumentApi(id, token);
      setMessage({
        type: 'success',
        text: `Reprocessed "${filename}" — ${res.chunks} chunks re-indexed (${res.processing_status}).`,
      });
      await loadDocuments();
    } catch (err: any) {
      setMessage({ type: 'error', text: err.message || 'Reprocess failed' });
    } finally {
      setReprocessingId(null);
    }
  };

  const canUpload = role === 'manager' || role === 'admin';

  const formatDate = (iso: string) => {
    const d = new Date(iso);
    return isNaN(d.getTime()) ? iso : d.toLocaleString();
  };

  return (
    <div className="flex-1 overflow-y-auto p-8 max-w-6xl w-full mx-auto space-y-8">
      <div>
        <h2 className="text-xl font-bold text-slate-100">Document Knowledge Base</h2>
        <p className="text-sm text-slate-400 mt-1">
          Intelligent layout-aware parsing (PDF, DOCX, TXT, MD, HTML), Presidio PII redaction, sentence-aware chunking, and dual-index (dense + BM25) vectorization.
        </p>
      </div>

      {/* Upload Box (Managers & Admins) */}
      {canUpload ? (
        <div className="border border-slate-800 bg-slate-900/60 rounded-2xl p-6 space-y-4 shadow-sm">
          <div className="flex items-center justify-between">
            <div className="flex items-center space-x-2 text-sm font-semibold text-slate-200">
              <Upload className="w-4 h-4 text-blue-400" />
              <span>Ingest New Document</span>
            </div>
            <span className="text-xs text-slate-500">
              Supported: PDF, DOCX, TXT, MD, HTML (max 50MB)
            </span>
          </div>

          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,.docx,.txt,.md,.html"
            onChange={handleFileChosen}
            className="hidden"
          />

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 items-end">
            <div>
              <label className="block text-xs font-medium text-slate-400 mb-1">Department</label>
              <select
                value={department}
                onChange={(e) => setDepartment(e.target.value)}
                className="w-full text-xs bg-slate-800 border border-slate-700 rounded-lg p-2.5 text-slate-200 focus:outline-none focus:border-blue-500"
              >
                <option value="engineering">Engineering</option>
                <option value="hr">HR</option>
                <option value="finance">Finance</option>
                <option value="it">IT</option>
                <option value="legal">Legal</option>
                <option value="general">General (Company-Wide)</option>
              </select>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-400 mb-1">Confidentiality Tier</label>
              <select
                value={confidentiality}
                onChange={(e) => setConfidentiality(e.target.value)}
                className="w-full text-xs bg-slate-800 border border-slate-700 rounded-lg p-2.5 text-slate-200 focus:outline-none focus:border-blue-500"
              >
                <option value="public">Public</option>
                <option value="internal">Internal (All Employees)</option>
                <option value="confidential">Confidential (Managers & Admins)</option>
                <option value="restricted" disabled={role !== 'admin'}>
                  Restricted (Admin Only)
                </option>
              </select>
            </div>

            <div className="flex justify-end">
              <button
                type="button"
                onClick={handleUploadButtonClick}
                disabled={uploading}
                className="w-full md:w-auto px-5 py-2.5 rounded-lg bg-blue-600 text-white text-xs font-semibold hover:bg-blue-500 disabled:opacity-40 transition flex items-center justify-center space-x-2 shadow-sm"
              >
                {uploading ? (
                  <RefreshCw className="w-4 h-4 animate-spin" />
                ) : (
                  <Upload className="w-4 h-4" />
                )}
                <span>{uploading ? 'Extracting & Indexing...' : 'Upload Document'}</span>
              </button>
            </div>
          </div>

          {message && (
            <div
              className={`p-3 rounded-lg text-xs flex items-center space-x-2 ${
                message.type === 'success'
                  ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20'
                  : 'bg-rose-500/10 text-rose-400 border border-rose-500/20'
              }`}
            >
              {message.type === 'success' ? (
                <CheckCircle className="w-4 h-4 flex-shrink-0" />
              ) : (
                <AlertTriangle className="w-4 h-4 flex-shrink-0" />
              )}
              <span>{message.text}</span>
            </div>
          )}
        </div>
      ) : (
        <div className="p-4 rounded-xl bg-slate-800/40 border border-slate-800 text-xs text-slate-400">
          Upload privileges require Manager or Admin role. Switch role in the top bar to upload documents.
        </div>
      )}

      {/* Documents List */}
      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 className="text-sm font-semibold text-slate-200 flex items-center gap-2">
            <span>Indexed Documents</span>
            <span className="text-xs font-mono text-slate-500">({documents.length})</span>
          </h3>
          <div className="flex items-center gap-2">
            <input
              type="text"
              value={docSearch}
              onChange={(e) => setDocSearch(e.target.value)}
              placeholder="Filter by name, dept, or tier..."
              className="px-3 py-1.5 rounded-lg bg-slate-900 border border-slate-800 text-xs text-slate-200 placeholder:text-slate-500 focus:outline-none focus:border-blue-500 w-52"
            />
            <button
              onClick={loadDocuments}
              className="text-xs text-slate-400 hover:text-slate-200 flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-slate-900 border border-slate-800"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
              <span>Refresh</span>
            </button>
          </div>
        </div>

        {(() => {
          const q = docSearch.trim().toLowerCase();
          const filteredDocs = q
            ? documents.filter(
                (d) =>
                  d.filename.toLowerCase().includes(q) ||
                  d.department.toLowerCase().includes(q) ||
                  d.confidentiality.toLowerCase().includes(q)
              )
            : documents;
          return filteredDocs.length === 0 ? (
          <div className="text-center py-12 border border-dashed border-slate-800 rounded-2xl text-slate-500 text-xs">
            {documents.length === 0
              ? 'No documents visible for your current permission level.'
              : 'No documents match your filter.'}
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-3">
            {filteredDocs.map((doc) => (
              <div
                key={doc.id}
                className="border border-slate-800 bg-slate-900/60 rounded-xl p-4 hover:border-slate-700/80 transition flex flex-col md:flex-row md:items-center justify-between gap-4"
              >
                <div className="space-y-1.5 max-w-2xl">
                  <div className="flex flex-wrap items-center gap-2">
                    <FileText className="w-4 h-4 text-blue-400 flex-shrink-0" />
                    <span className="text-sm font-medium text-slate-100">{doc.filename}</span>
                    <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-blue-500/10 text-blue-300 border border-blue-500/20 uppercase">
                      {doc.file_type || 'txt'}
                    </span>
                    <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-slate-800 text-slate-400 border border-slate-700 uppercase">
                      {doc.department}
                    </span>
                    <span
                      className={`text-[10px] font-mono px-2 py-0.5 rounded border uppercase ${
                        doc.confidentiality === 'restricted'
                          ? 'bg-rose-500/10 text-rose-400 border-rose-500/20'
                          : doc.confidentiality === 'confidential'
                          ? 'bg-purple-500/10 text-purple-400 border-purple-500/20'
                          : 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20'
                      }`}
                    >
                      {doc.confidentiality}
                    </span>
                    <span
                      className={`text-[10px] font-mono px-2 py-0.5 rounded border uppercase ${
                        doc.processing_status === 'failed'
                          ? 'bg-rose-500/10 text-rose-400 border-rose-500/20'
                          : doc.processing_status === 'processing'
                          ? 'bg-amber-500/10 text-amber-300 border-amber-500/20'
                          : 'bg-emerald-500/10 text-emerald-300 border-emerald-500/20'
                      }`}
                    >
                      {doc.processing_status || 'completed'}
                    </span>
                    {doc.is_superseded && (
                      <span className="text-[10px] font-mono px-2 py-0.5 rounded border uppercase bg-amber-500/10 text-amber-400 border-amber-500/30">
                        Superseded
                      </span>
                    )}
                  </div>

                  {doc.summary && (
                    <p className="text-xs text-slate-400 line-clamp-2">{doc.summary}</p>
                  )}

                  {/* Upload date */}
                  <div className="flex items-center gap-1.5 text-[11px] text-slate-500 font-mono">
                    <Clock className="w-3 h-3" />
                    <span>Uploaded: {formatDate(doc.created_at)}</span>
                  </div>

                  {/* Extracted Entities */}
                  {doc.entities && doc.entities.length > 0 && (
                    <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
                      <span className="text-[10px] text-blue-400 font-mono font-medium">Entities:</span>
                      {doc.entities.slice(0, 6).map((ent, idx) => (
                        <span
                          key={idx}
                          className="text-[10px] font-mono bg-blue-500/10 text-blue-300 border border-blue-500/20 px-1.5 py-0.2 rounded"
                        >
                          {ent.text} ({ent.label})
                        </span>
                      ))}
                    </div>
                  )}

                  {/* Redacted PII badges */}
                  {doc.pii_types_redacted && doc.pii_types_redacted.length > 0 && (
                    <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
                      <span className="text-[10px] text-amber-400 font-mono font-medium">PII Redacted:</span>
                      {doc.pii_types_redacted.map((pii, idx) => (
                        <span
                          key={idx}
                          className="text-[10px] font-mono bg-amber-500/10 text-amber-300 border border-amber-500/20 px-1.5 py-0.2 rounded"
                        >
                          {pii}
                        </span>
                      ))}
                    </div>
                  )}
                </div>

                <div className="flex items-center space-x-3 text-xs font-mono text-slate-400">
                  <div className="text-right">
                    <div>{doc.chunk_count} chunks</div>
                    <div className="text-[10px] text-slate-500">{(doc.file_size / 1024).toFixed(1)} KB</div>
                  </div>
                  <button
                    onClick={() => handleViewDocument(doc.id)}
                    disabled={loadingView}
                    className="p-2 rounded-lg bg-slate-800 text-slate-300 hover:text-white hover:bg-slate-700 transition"
                    title="View extracted text & chunks"
                  >
                    <Eye className="w-4 h-4" />
                  </button>
                  {canUpload && (
                    <button
                      onClick={() => handleReprocess(doc.id, doc.filename)}
                      disabled={reprocessingId === doc.id}
                      className="p-2 rounded-lg bg-blue-500/10 text-blue-400 hover:bg-blue-500/20 disabled:opacity-50 transition"
                      title="Re-extract, re-chunk & re-index document"
                    >
                      <RefreshCw className={`w-4 h-4 ${reprocessingId === doc.id ? 'animate-spin' : ''}`} />
                    </button>
                  )}
                  {role === 'admin' && (
                    <button
                      onClick={() => handleDelete(doc.id, doc.filename)}
                      className="p-2 rounded-lg bg-rose-500/10 text-rose-400 hover:bg-rose-500/20 transition"
                      title="Delete document and chunks"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        );
        })()}
      </div>

      {/* Knowledge Graph Summary */}
      {graph && graph.nodes.length > 0 && (
        <div className="border border-slate-800 bg-slate-900/60 rounded-2xl p-6 space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-200 flex items-center gap-2">
              <Network className="w-4 h-4 text-blue-400" />
              <span>Knowledge Graph (ACL-Filtered Entities &amp; Supersedes Links)</span>
            </h3>
            <span className="text-xs font-mono text-slate-400">
              {graph.nodes.filter((n) => n.type === 'document').length} docs •{' '}
              {graph.nodes.filter((n) => n.type === 'entity').length} entities •{' '}
              {graph.edges.length} edges
            </span>
          </div>

          <div className="flex flex-wrap gap-2">
            {graph.nodes
              .filter((n) => n.type === 'entity')
              .slice(0, 20)
              .map((ent) => (
                <span
                  key={ent.id}
                  className="text-[11px] font-mono px-2.5 py-1 rounded-full bg-slate-800 border border-slate-700 text-slate-300"
                >
                  <span className="text-blue-400">{ent.entity_label}:</span> {ent.label}
                </span>
              ))}
          </div>

          {graph.edges.some((e) => e.relation === 'SUPERSEDES') && (
            <div className="pt-2 border-t border-slate-800 space-y-1 text-xs">
              <div className="text-amber-400 font-medium">Policy Supersession Links:</div>
              {graph.edges
                .filter((e) => e.relation === 'SUPERSEDES')
                .map((e, i) => {
                  const src = graph.nodes.find((n) => n.id === e.source)?.label || e.source;
                  const tgt = graph.nodes.find((n) => n.id === e.target)?.label || e.target;
                  return (
                    <div key={i} className="font-mono text-[11px] text-slate-300">
                      {src} <span className="text-amber-400">--[SUPERSEDES]--&gt;</span> {tgt}
                    </div>
                  );
                })}
            </div>
          )}
        </div>
      )}

      {/* Document Viewer Modal */}
      {viewingDoc && (
        <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-800 rounded-2xl max-w-3xl w-full max-h-[85vh] flex flex-col shadow-2xl">
            <div className="flex items-center justify-between px-6 py-4 border-b border-slate-800">
              <div className="space-y-0.5">
                <h3 className="text-base font-semibold text-slate-100 flex items-center gap-2">
                  <FileText className="w-4 h-4 text-blue-400" />
                  <span>{viewingDoc.filename}</span>
                </h3>
                <div className="text-xs font-mono text-slate-400">
                  {viewingDoc.file_type.toUpperCase()} • {viewingDoc.department} • {viewingDoc.confidentiality} • {viewingDoc.chunk_count} chunks • Status: {viewingDoc.processing_status}
                </div>
              </div>
              <button
                onClick={() => setViewingDoc(null)}
                className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 transition"
                aria-label="Close document viewer"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="flex-1 overflow-y-auto p-6 space-y-4">
              {viewingDoc.chunks && viewingDoc.chunks.length > 0 ? (
                viewingDoc.chunks.map((chunk) => (
                  <div
                    key={chunk.id}
                    className="p-4 rounded-xl bg-slate-950 border border-slate-800 space-y-1.5"
                  >
                    <div className="flex items-center justify-between text-[11px] font-mono text-slate-500">
                      <span>
                        Chunk #{chunk.chunk_index} • Page {chunk.page_number ?? 1}
                      </span>
                      {chunk.heading_context && (
                        <span className="text-blue-400 truncate max-w-md">{chunk.heading_context}</span>
                      )}
                    </div>
                    <p className="text-xs text-slate-200 whitespace-pre-wrap leading-relaxed">
                      {chunk.text}
                    </p>
                  </div>
                ))
              ) : (
                <pre className="text-xs text-slate-300 whitespace-pre-wrap font-sans leading-relaxed bg-slate-950 p-4 rounded-xl border border-slate-800">
                  {viewingDoc.content || 'No extractable text found in this document.'}
                </pre>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
