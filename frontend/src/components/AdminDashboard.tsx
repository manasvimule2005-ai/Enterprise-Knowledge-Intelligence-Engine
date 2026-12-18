import React, { useState, useEffect } from 'react';
import { getAuditLogsApi, getKnowledgeGapsApi, getContradictionsApi, AuditEntry } from '../api/client';
import { Activity, AlertCircle, GitCompare, RefreshCw, ShieldAlert, CheckCircle2 } from 'lucide-react';

interface AdminDashboardProps {
  token: string;
}

export const AdminDashboard: React.FC<AdminDashboardProps> = ({ token }) => {
  const [auditLogs, setAuditLogs] = useState<AuditEntry[]>([]);
  const [gaps, setGaps] = useState<any>(null);
  const [contradictions, setContradictions] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string>('');
  const [auditFilter, setAuditFilter] = useState<'all' | 'grounded' | 'abstained'>('all');

  const loadData = async () => {
    setLoading(true);
    setError('');
    try {
      const [logs, gapsData, contraData] = await Promise.all([
        getAuditLogsApi(token),
        getKnowledgeGapsApi(token),
        getContradictionsApi(token),
      ]);
      setAuditLogs(logs);
      setGaps(gapsData);
      setContradictions(contraData?.contradictions || []);
    } catch (err: any) {
      setError(err?.message || 'Failed to load admin analytics');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [token]);

  return (
    <div className="flex-1 overflow-y-auto p-8 max-w-6xl w-full mx-auto space-y-8">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-bold text-slate-100">Enterprise Intelligence & Governance</h2>
          <p className="text-sm text-slate-400 mt-1">
            Query audit logging, knowledge-gap clustering, and multi-source contradiction analysis.
          </p>
        </div>
        <button
          onClick={loadData}
          className="px-3 py-1.5 rounded-lg bg-slate-800 text-slate-300 text-xs font-medium hover:bg-slate-700 transition flex items-center space-x-1.5"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
          <span>Refresh</span>
        </button>
      </div>

      {/* Analytics KPI cards */}
      {error && (
        <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300">
          {error}
        </div>
      )}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800 space-y-2">
          <div className="flex items-center justify-between text-slate-400 text-xs">
            <span>Audit Trail Records</span>
            <Activity className="w-4 h-4 text-blue-400" />
          </div>
          <div className="text-2xl font-bold font-mono text-slate-100">{auditLogs.length}</div>
          <div className="text-[11px] text-slate-500">Every query, retrieved chunks, and latency recorded</div>
        </div>

        <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800 space-y-2">
          <div className="flex items-center justify-between text-slate-400 text-xs">
            <span>Knowledge Gap Clusters</span>
            <AlertCircle className="w-4 h-4 text-amber-400" />
          </div>
          <div className="text-2xl font-bold font-mono text-slate-100">
            {gaps?.clusters?.length || 0}
          </div>
          <div className="text-[11px] text-slate-500">
            {gaps?.total_unanswered || 0} unanswered queries grouped by KMeans embedding
          </div>
        </div>

        <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800 space-y-2">
          <div className="flex items-center justify-between text-slate-400 text-xs">
            <span>Contradiction Alerts</span>
            <GitCompare className="w-4 h-4 text-purple-400" />
          </div>
          <div className="text-2xl font-bold font-mono text-slate-100">{contradictions.length}</div>
          <div className="text-[11px] text-slate-500">Conflicting policy statements detected across documents</div>
        </div>
      </div>

      {/* Knowledge Gaps Section */}
      {gaps?.clusters && gaps.clusters.length > 0 && (
        <div className="border border-slate-800 bg-slate-900/60 rounded-2xl p-6 space-y-4">
          <h3 className="text-sm font-semibold text-slate-200 flex items-center gap-2">
            <AlertCircle className="w-4 h-4 text-amber-400" />
            <span>Unanswered Questions Clustering (Knowledge Gaps)</span>
          </h3>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {gaps.clusters.map((cluster: any, idx: number) => (
              <div key={idx} className="p-4 rounded-xl bg-slate-800/40 border border-slate-700/60 space-y-2">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-semibold text-slate-200">Cluster #{cluster.cluster_id + 1}</span>
                  <span className="text-slate-400 font-mono text-[11px]">{cluster.size} queries</span>
                </div>
                <div className="text-xs text-blue-400 font-medium bg-blue-500/10 p-2 rounded border border-blue-500/20">
                  "{cluster.representative}"
                </div>
                <ul className="text-[11px] text-slate-400 space-y-1 list-disc list-inside">
                  {cluster.queries.slice(0, 3).map((q: string, i: number) => (
                    <li key={i} className="truncate">{q}</li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Contradiction Alerts Section */}
      {contradictions.length > 0 && (
        <div className="border border-slate-800 bg-slate-900/60 rounded-2xl p-6 space-y-4">
          <h3 className="text-sm font-semibold text-slate-200 flex items-center gap-2">
            <GitCompare className="w-4 h-4 text-purple-400" />
            <span>Detected Policy Contradictions ({contradictions.length})</span>
          </h3>
          <div className="space-y-3">
            {contradictions.map((c: any, idx: number) => (
              <div key={idx} className="p-4 rounded-xl bg-slate-800/40 border border-slate-700/60 space-y-2 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-purple-300">
                    {c.doc_a || c.source_a || 'Document A'} vs {c.doc_b || c.source_b || 'Document B'}
                  </span>
                  {typeof c.similarity === 'number' && (
                    <span className="font-mono text-[11px] text-slate-400">
                      similarity: {c.similarity.toFixed(2)}
                    </span>
                  )}
                </div>
                <p className="text-slate-300 leading-relaxed">
                  {c.reason || c.description || c.snippet || JSON.stringify(c)}
                </p>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Audit Log Table */}
      <div className="border border-slate-800 bg-slate-900/60 rounded-2xl p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-slate-200 flex items-center gap-2">
            <Activity className="w-4 h-4 text-blue-400" />
            <span>Security Audit Trail</span>
          </h3>
          <div className="flex items-center gap-1.5 text-xs">
            {(['all', 'grounded', 'abstained'] as const).map((f) => (
              <button
                key={f}
                type="button"
                onClick={() => setAuditFilter(f)}
                className={`px-2.5 py-1 rounded-lg capitalize transition ${
                  auditFilter === f
                    ? 'bg-blue-600 text-white'
                    : 'bg-slate-800 text-slate-400 hover:text-slate-200'
                }`}
              >
                {f}
              </button>
            ))}
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 text-slate-400 font-mono uppercase text-[10px]">
              <tr>
                <th className="py-2.5 px-3">Timestamp</th>
                <th className="py-2.5 px-3">Query</th>
                <th className="py-2.5 px-3">Grounded</th>
                <th className="py-2.5 px-3">Abstained</th>
                <th className="py-2.5 px-3">Faithfulness</th>
                <th className="py-2.5 px-3">Latency</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 font-mono">
              {(() => {
                const filteredLogs = auditLogs.filter((log) =>
                  auditFilter === 'grounded'
                    ? log.grounded
                    : auditFilter === 'abstained'
                    ? log.abstained
                    : true
                );
                return filteredLogs.length === 0 ? (
                <tr>
                  <td colSpan={6} className="text-center py-6 text-slate-500">
                    No matching audit records found.
                  </td>
                </tr>
              ) : (
                filteredLogs.map((log) => (
                  <tr key={log.id} className="hover:bg-slate-800/30 transition">
                    <td className="py-2.5 px-3 text-slate-400 whitespace-nowrap">
                      {new Date(log.created_at).toLocaleTimeString()}
                    </td>
                    <td className="py-2.5 px-3 font-sans text-slate-200 max-w-xs truncate" title={log.query}>
                      {log.query}
                    </td>
                    <td className="py-2.5 px-3">
                      {log.grounded ? (
                        <span className="px-2 py-0.5 rounded bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 text-[10px]">Yes</span>
                      ) : (
                        <span className="px-2 py-0.5 rounded bg-slate-800 text-slate-400 text-[10px]">No</span>
                      )}
                    </td>
                    <td className="py-2.5 px-3">
                      {log.abstained ? (
                        <span className="px-2 py-0.5 rounded bg-rose-500/10 text-rose-400 border border-rose-500/20 text-[10px]">Yes</span>
                      ) : (
                        <span className="px-2 py-0.5 rounded bg-slate-800 text-slate-400 text-[10px]">No</span>
                      )}
                    </td>
                    <td className="py-2.5 px-3 text-slate-300">
                      {(log.faithfulness_score * 100).toFixed(0)}%
                    </td>
                    <td className="py-2.5 px-3 text-slate-400">{log.latency_ms.toFixed(0)}ms</td>
                  </tr>
                ))
              );
              })()}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
