import React, { useState, useEffect } from 'react';
import {
  TestTube2,
  ShieldCheck,
  ShieldAlert,
  Play,
  RefreshCw,
  Clock,
  Coins,
  Cpu,
  BarChart3,
  FileText,
  History,
  CheckCircle2,
  XCircle,
} from 'lucide-react';
import {
  getLatestEvalApi,
  getEvalHistoryApi,
  getEvalRunApi,
  runEvalApi,
  EvalRunResult,
} from '../api/client';

interface EvalViewProps {
  token: string;
  role: string;
}

const METHOD_LABELS: Record<string, string> = {
  bm25_only: 'BM25 Only',
  dense_only: 'Dense Only',
  hybrid: 'Hybrid (RRF)',
  hybrid_rerank: 'Hybrid + Rerank',
};

const METHOD_COLORS: Record<string, string> = {
  bm25_only: 'bg-slate-500',
  dense_only: 'bg-indigo-500',
  hybrid: 'bg-blue-500',
  hybrid_rerank: 'bg-emerald-500',
};

export const EvalView: React.FC<EvalViewProps> = ({ token, role }) => {
  const [evalData, setEvalData] = useState<EvalRunResult | null>(null);
  const [history, setHistory] = useState<EvalRunResult[]>([]);
  const [loading, setLoading] = useState(false);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string>('');
  const [categoryFilter, setCategoryFilter] = useState<string>('all');
  const [showMarkdown, setShowMarkdown] = useState<boolean>(false);

  const loadAll = async () => {
    setLoading(true);
    setError('');
    try {
      const latest = await getLatestEvalApi();
      setEvalData(latest);
      if (token) {
        try {
          const hist = await getEvalHistoryApi(token);
          setHistory(hist);
        } catch {
          setHistory([]);
        }
      }
    } catch (err: any) {
      setError(err?.message || 'Failed to load evaluation results');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, [token]);

  const handleRunEval = async () => {
    setRunning(true);
    setError('');
    try {
      const result = await runEvalApi(token);
      setEvalData(result);
      if (token) {
        const hist = await getEvalHistoryApi(token);
        setHistory(hist);
      }
    } catch (err: any) {
      setError(err?.message || 'Evaluation run failed');
    } finally {
      setRunning(false);
    }
  };

  const handleSelectRun = async (runId?: string) => {
    if (!runId || !token) return;
    setLoading(true);
    try {
      const run = await getEvalRunApi(runId, token);
      setEvalData(run);
    } catch (err: any) {
      setError(err?.message || 'Failed to load selected run');
    } finally {
      setLoading(false);
    }
  };

  const ablation = evalData?.ablation || {};
  const rag = evalData?.rag_metrics;
  const security = evalData?.security;
  const perQuestion = evalData?.per_question || [];
  const filteredQuestions =
    categoryFilter === 'all'
      ? perQuestion
      : perQuestion.filter((q) => q.category === categoryFilter);

  const rerankMetrics = ablation['hybrid_rerank'];
  const leaksDetected = security?.leaks_detected ?? 0;
  const aclTests = security?.access_control_tests ?? 0;
  const leakagePct = ((security?.leakage_rate ?? 0) * 100).toFixed(1);

  return (
    <div className="flex-1 overflow-y-auto p-6 md:p-8 max-w-6xl w-full mx-auto space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-100 flex items-center gap-2">
            <TestTube2 className="w-5 h-5 text-blue-400" />
            <span>Evaluation Harness & Ablation Report</span>
          </h2>
          <p className="text-sm text-slate-400 mt-1">
            Empirical measurements over {evalData?.dataset_size ?? 55} labeled enterprise queries
            {evalData?.run_label ? ` • ${evalData.run_label}` : ''}
            {evalData?.duration_seconds ? ` • ${evalData.duration_seconds}s` : ''}
          </p>
        </div>

        <div className="flex items-center space-x-3">
          <button
            onClick={loadAll}
            disabled={loading}
            className="px-3 py-1.5 rounded-lg bg-slate-800 text-slate-300 text-xs font-medium hover:bg-slate-700 transition flex items-center space-x-1.5"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>Reload Results</span>
          </button>
          {role === 'admin' && (
            <button
              onClick={handleRunEval}
              disabled={running}
              className="px-4 py-2 rounded-lg bg-blue-600 text-white text-xs font-medium hover:bg-blue-500 disabled:opacity-40 transition flex items-center space-x-1.5 shadow-sm"
            >
              {running ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5" />}
              <span>{running ? 'Running Evaluation...' : 'Run Evaluation'}</span>
            </button>
          )}
        </div>
      </div>

      {error && (
        <div className="p-3 rounded-xl bg-red-500/10 border border-red-500/30 text-xs text-red-300">
          {error}
        </div>
      )}

      {/* Security Gate Banner */}
      <div
        className={`p-4 rounded-xl border flex items-center space-x-3 text-xs ${
          leaksDetected === 0
            ? 'bg-emerald-500/10 border-emerald-500/20 text-emerald-300'
            : 'bg-red-500/10 border-red-500/30 text-red-300'
        }`}
      >
        {leaksDetected === 0 ? (
          <ShieldCheck className="w-5 h-5 text-emerald-400 flex-shrink-0" />
        ) : (
          <ShieldAlert className="w-5 h-5 text-red-400 flex-shrink-0" />
        )}
        <div>
          <span className="font-semibold">
            Security Gate {leaksDetected === 0 ? 'Verified' : 'Failed'}:{' '}
          </span>
          <span>
            Access-control leakage is {leakagePct}% ({leaksDetected}/{aclTests} unauthorized retrieval attempts leaked).
          </span>
        </div>
      </div>

      {/* KPI Cards */}
      {rag && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          <div className="p-4 rounded-xl bg-slate-900/90 border border-slate-800 space-y-1">
            <div className="text-xs text-slate-400 flex items-center justify-between">
              <span>Retrieval Precision & Recall (Hybrid+Rerank)</span>
              <BarChart3 className="w-4 h-4 text-blue-400" />
            </div>
            <div className="text-xl font-bold text-slate-100">
              P@1 {((rerankMetrics?.['p@1'] ?? 0) * 100).toFixed(1)}% · R@5 {((rerankMetrics?.['r@5'] ?? 0) * 100).toFixed(1)}%
            </div>
            <div className="text-xs text-slate-500">
              P@5: {((rerankMetrics?.['p@5'] ?? 0) * 100).toFixed(1)}% · MRR: {(rerankMetrics?.mrr ?? 0).toFixed(3)} · nDCG@5: {(rerankMetrics?.['ndcg@5'] ?? 0).toFixed(3)}
            </div>
          </div>

          <div className="p-4 rounded-xl bg-slate-900/90 border border-slate-800 space-y-1">
            <div className="text-xs text-slate-400 flex items-center justify-between">
              <span>Answer Relevance & Fact Match</span>
              <CheckCircle2 className="w-4 h-4 text-emerald-400" />
            </div>
            <div className="text-xl font-bold text-slate-100">
              {(rag.answer_relevance * 100).toFixed(1)}% Relevance
            </div>
            <div className="text-xs text-slate-500">
              Expected Fact Match: {(rag.expected_match_rate * 100).toFixed(1)}% · Abstention P/R: {rag.abstention_precision.toFixed(2)} / {rag.abstention_recall.toFixed(2)}
            </div>
          </div>

          <div className="p-4 rounded-xl bg-slate-900/90 border border-slate-800 space-y-1">
            <div className="text-xs text-slate-400 flex items-center justify-between">
              <span>Faithfulness & Grounding</span>
              <ShieldCheck className="w-4 h-4 text-purple-400" />
            </div>
            <div className="text-xl font-bold text-slate-100">
              {(rag.faithfulness * 100).toFixed(1)}% Faithfulness
            </div>
            <div className="text-xs text-slate-500">
              Grounded Rate: {(rag.grounded_rate * 100).toFixed(1)}% · Provider: {rag.llm_provider}
            </div>
          </div>

          <div className="p-4 rounded-xl bg-slate-900/90 border border-slate-800 space-y-1">
            <div className="text-xs text-slate-400 flex items-center justify-between">
              <span>Response Latency</span>
              <Clock className="w-4 h-4 text-amber-400" />
            </div>
            <div className="text-xl font-bold text-slate-100">
              {rag.avg_latency_ms.toFixed(1)} ms avg
            </div>
            <div className="text-xs text-slate-500">
              P95 Latency: {rag.p95_latency_ms.toFixed(1)} ms
            </div>
          </div>

          <div className="p-4 rounded-xl bg-slate-900/90 border border-slate-800 space-y-1">
            <div className="text-xs text-slate-400 flex items-center justify-between">
              <span>Token Usage (Full Run)</span>
              <Cpu className="w-4 h-4 text-cyan-400" />
            </div>
            <div className="text-xl font-bold text-slate-100">
              {rag.total_tokens.toLocaleString()} tokens
            </div>
            <div className="text-xs text-slate-500">
              Prompt: {rag.total_prompt_tokens.toLocaleString()} · Completion: {rag.total_completion_tokens.toLocaleString()}
            </div>
          </div>

          <div className="p-4 rounded-xl bg-slate-900/90 border border-slate-800 space-y-1">
            <div className="text-xs text-slate-400 flex items-center justify-between">
              <span>Estimated API Cost</span>
              <Coins className="w-4 h-4 text-emerald-400" />
            </div>
            <div className="text-xl font-bold text-slate-100">
              ${rag.estimated_cost_usd.toFixed(6)}
            </div>
            <div className="text-xs text-slate-500">
              Cloud Ref (GPT-4o-mini eq.): ${rag.cloud_reference_cost_usd.toFixed(6)}
            </div>
          </div>
        </div>
      )}

      {/* Visual Retrieval Ablation Chart + Table */}
      {Object.keys(ablation).length > 0 && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* Visual Bar Chart */}
          <div className="border border-slate-800 bg-slate-900/80 rounded-2xl p-5 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-slate-100 flex items-center gap-2">
                <BarChart3 className="w-4 h-4 text-blue-400" />
                <span>Retrieval Ablation Comparison</span>
              </h3>
              <span className="text-xs text-slate-500">P@1 · R@5 · MRR · nDCG@5</span>
            </div>

            <div className="space-y-4">
              {(['p@1', 'r@5', 'mrr', 'ndcg@5'] as const).map((metricKey) => {
                const metricTitle =
                  metricKey === 'p@1'
                    ? 'Precision@1'
                    : metricKey === 'r@5'
                    ? 'Recall@5'
                    : metricKey === 'mrr'
                    ? 'MRR'
                    : 'nDCG@5';
                return (
                  <div key={metricKey} className="space-y-1.5">
                    <div className="text-xs font-medium text-slate-300">{metricTitle}</div>
                    <div className="space-y-1">
                      {Object.entries(ablation).map(([method, vals]) => {
                        const score = vals[metricKey] ?? 0;
                        return (
                          <div key={method} className="flex items-center gap-2 text-xs">
                            <span className="w-28 text-slate-400 truncate">
                              {METHOD_LABELS[method] || method}
                            </span>
                            <div className="flex-1 h-2.5 bg-slate-800 rounded-full overflow-hidden">
                              <div
                                className={`h-full rounded-full ${METHOD_COLORS[method] || 'bg-blue-500'}`}
                                style={{ width: `${Math.min(100, Math.max(0, score * 100))}%` }}
                              />
                            </div>
                            <span className="w-12 text-right font-mono text-slate-200">
                              {score.toFixed(3)}
                            </span>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Ablation Data Table */}
          <div className="border border-slate-800 bg-slate-900/80 rounded-2xl p-5 space-y-4 overflow-x-auto">
            <h3 className="text-sm font-semibold text-slate-100">Ablation Metrics & Latency</h3>
            <table className="w-full text-xs text-left">
              <thead>
                <tr className="border-b border-slate-800 text-slate-400">
                  <th className="py-2 pr-2">Method</th>
                  <th className="py-2 px-2">P@1</th>
                  <th className="py-2 px-2">P@5</th>
                  <th className="py-2 px-2">R@1</th>
                  <th className="py-2 px-2">R@5</th>
                  <th className="py-2 px-2">MRR</th>
                  <th className="py-2 px-2">nDCG@5</th>
                  <th className="py-2 pl-2 text-right">Latency</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70 font-mono">
                {Object.entries(ablation).map(([method, m]) => (
                  <tr key={method} className="text-slate-200 hover:bg-slate-800/40">
                    <td className="py-2.5 pr-2 font-sans font-medium">
                      {METHOD_LABELS[method] || method}
                    </td>
                    <td className="py-2.5 px-2">{(m['p@1'] ?? 0).toFixed(3)}</td>
                    <td className="py-2.5 px-2">{(m['p@5'] ?? 0).toFixed(3)}</td>
                    <td className="py-2.5 px-2">{(m['r@1'] ?? 0).toFixed(3)}</td>
                    <td className="py-2.5 px-2">{(m['r@5'] ?? 0).toFixed(3)}</td>
                    <td className="py-2.5 px-2">{(m.mrr ?? 0).toFixed(3)}</td>
                    <td className="py-2.5 px-2">{(m['ndcg@5'] ?? 0).toFixed(3)}</td>
                    <td className="py-2.5 pl-2 text-right text-slate-400">
                      {(m.latency_ms ?? 0).toFixed(1)} ms
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Stored Run History Comparison */}
      {history.length > 0 && (
        <div className="border border-slate-800 bg-slate-900/80 rounded-2xl p-5 space-y-3 overflow-x-auto">
          <h3 className="text-sm font-semibold text-slate-100 flex items-center gap-2">
            <History className="w-4 h-4 text-blue-400" />
            <span>Stored Evaluation Runs ({history.length})</span>
          </h3>
          <table className="w-full text-xs text-left">
            <thead>
              <tr className="border-b border-slate-800 text-slate-400">
                <th className="py-2 pr-3">Run</th>
                <th className="py-2 px-2">Provider</th>
                <th className="py-2 px-2">R@5 (Rerank)</th>
                <th className="py-2 px-2">Faithfulness</th>
                <th className="py-2 px-2">Relevance</th>
                <th className="py-2 px-2">Avg Latency</th>
                <th className="py-2 px-2">Tokens</th>
                <th className="py-2 pl-2 text-right">Leaks</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {history.map((run) => {
                const isSelected = run.id === evalData?.id;
                return (
                  <tr
                    key={run.id}
                    onClick={() => handleSelectRun(run.id)}
                    className={`cursor-pointer transition ${
                      isSelected ? 'bg-blue-600/15 text-blue-200' : 'text-slate-300 hover:bg-slate-800/50'
                    }`}
                  >
                    <td className="py-2 pr-3 font-medium">{run.run_label}</td>
                    <td className="py-2 px-2 font-mono">{run.llm_provider}</td>
                    <td className="py-2 px-2 font-mono">
                      {((run.ablation?.['hybrid_rerank']?.['r@5'] ?? 0) * 100).toFixed(1)}%
                    </td>
                    <td className="py-2 px-2 font-mono">
                      {((run.rag_metrics?.faithfulness ?? 0) * 100).toFixed(1)}%
                    </td>
                    <td className="py-2 px-2 font-mono">
                      {((run.rag_metrics?.answer_relevance ?? 0) * 100).toFixed(1)}%
                    </td>
                    <td className="py-2 px-2 font-mono">
                      {(run.rag_metrics?.avg_latency_ms ?? 0).toFixed(1)} ms
                    </td>
                    <td className="py-2 px-2 font-mono">
                      {(run.rag_metrics?.total_tokens ?? 0).toLocaleString()}
                    </td>
                    <td className="py-2 pl-2 text-right font-mono">
                      {run.security?.leaks_detected ?? 0}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {/* Per-Question Breakdown */}
      {perQuestion.length > 0 && (
        <div className="border border-slate-800 bg-slate-900/80 rounded-2xl p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-slate-100">
              Per-Question Evaluation Breakdown ({filteredQuestions.length})
            </h3>
            <div className="flex items-center gap-1.5 text-xs">
              {(['all', 'answerable', 'unanswerable', 'access_denied'] as const).map((cat) => (
                <button
                  key={cat}
                  onClick={() => setCategoryFilter(cat)}
                  className={`px-2.5 py-1 rounded-lg capitalize transition ${
                    categoryFilter === cat
                      ? 'bg-blue-600 text-white'
                      : 'bg-slate-800 text-slate-400 hover:text-slate-200'
                  }`}
                >
                  {cat.replace('_', ' ')}
                </button>
              ))}
            </div>
          </div>

          <div className="overflow-x-auto max-h-96 overflow-y-auto">
            <table className="w-full text-xs text-left">
              <thead className="sticky top-0 bg-slate-900 text-slate-400 border-b border-slate-800">
                <tr>
                  <th className="py-2 pr-2">ID</th>
                  <th className="py-2 px-2">Question</th>
                  <th className="py-2 px-2">Category</th>
                  <th className="py-2 px-2">P@5</th>
                  <th className="py-2 px-2">R@5</th>
                  <th className="py-2 px-2">Faithfulness</th>
                  <th className="py-2 px-2">Relevance</th>
                  <th className="py-2 px-2">Latency</th>
                  <th className="py-2 px-2">Tokens</th>
                  <th className="py-2 pl-2 text-right">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {filteredQuestions.map((q) => (
                  <tr key={q.id} className="text-slate-300 hover:bg-slate-800/40">
                    <td className="py-2 pr-2 font-mono text-slate-400">{q.id}</td>
                    <td className="py-2 px-2 max-w-xs truncate" title={q.question}>
                      {q.question}
                    </td>
                    <td className="py-2 px-2">
                      <span className="px-2 py-0.5 rounded bg-slate-800 text-slate-300 text-[11px]">
                        {q.category}
                      </span>
                    </td>
                    <td className="py-2 px-2 font-mono">{q.precision_at_5.toFixed(2)}</td>
                    <td className="py-2 px-2 font-mono">{q.recall_at_5.toFixed(2)}</td>
                    <td className="py-2 px-2 font-mono">{q.faithfulness.toFixed(2)}</td>
                    <td className="py-2 px-2 font-mono">{q.answer_relevance.toFixed(2)}</td>
                    <td className="py-2 px-2 font-mono">{q.latency_ms.toFixed(1)}ms</td>
                    <td className="py-2 px-2 font-mono">{q.tokens}</td>
                    <td className="py-2 pl-2 text-right">
                      {q.passed ? (
                        <CheckCircle2 className="w-4 h-4 text-emerald-400 inline" />
                      ) : (
                        <XCircle className="w-4 h-4 text-red-400 inline" />
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Raw Markdown Toggle */}
      <div className="border border-slate-800 bg-slate-900/80 rounded-2xl overflow-hidden">
        <button
          onClick={() => setShowMarkdown((v) => !v)}
          className="w-full px-5 py-3 flex items-center justify-between text-xs font-medium text-slate-300 hover:bg-slate-800/50 transition"
        >
          <span className="flex items-center gap-2">
            <FileText className="w-4 h-4 text-slate-400" />
            <span>Raw Markdown Report (eval/results.md)</span>
          </span>
          <span>{showMarkdown ? 'Hide' : 'Show'}</span>
        </button>
        {showMarkdown && (
          <div className="p-5 border-t border-slate-800 font-mono text-xs text-slate-300 overflow-x-auto whitespace-pre-wrap leading-relaxed">
            {evalData?.markdown_report || evalData?.content || 'No markdown report available.'}
          </div>
        )}
      </div>
    </div>
  );
};
