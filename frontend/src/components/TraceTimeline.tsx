import React, { useState } from 'react';
import {
  CheckCircle2,
  Clock,
  Brain,
  Search,
  ShieldCheck,
  RefreshCw,
  ChevronDown,
  ChevronUp,
} from 'lucide-react';
import { TraceStep } from '../api/client';

interface TraceTimelineProps {
  trace: TraceStep[];
  grounded: boolean;
  faithfulness: number;
  abstained: boolean;
  latencyMs: number;
}

export const TraceTimeline: React.FC<TraceTimelineProps> = ({
  trace,
  faithfulness,
  abstained,
  latencyMs,
}) => {
  const [expanded, setExpanded] = useState(false);

  const getStepIcon = (step: string) => {
    switch (step) {
      case 'sanitize':
        return <ShieldCheck className="w-3.5 h-3.5 text-emerald-400" />;
      case 'intent':
        return <Brain className="w-3.5 h-3.5 text-blue-400" />;
      case 'plan':
        return <Clock className="w-3.5 h-3.5 text-purple-400" />;
      case 'retrieve':
        return <Search className="w-3.5 h-3.5 text-cyan-400" />;
      case 'verify':
        return <CheckCircle2 className="w-3.5 h-3.5 text-amber-400" />;
      case 'reformulate':
        return <RefreshCw className="w-3.5 h-3.5 text-orange-400" />;
      case 'ground':
        return <ShieldCheck className="w-3.5 h-3.5 text-indigo-400" />;
      default:
        return <CheckCircle2 className="w-3.5 h-3.5 text-slate-400" />;
    }
  };

  return (
    <div className="bg-slate-900/60 border border-slate-800 rounded-xl overflow-hidden">
      <button
        type="button"
        onClick={() => setExpanded((v) => !v)}
        className="w-full px-4 py-2.5 flex flex-wrap items-center justify-between gap-2 hover:bg-slate-800/40 transition text-left"
      >
        <div className="flex items-center space-x-2">
          <Brain className="w-3.5 h-3.5 text-blue-400" />
          <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-300">
            Agent Trace ({trace.length} steps)
          </span>
        </div>
        <div className="flex items-center space-x-2 text-[11px] font-mono">
          <span className="text-slate-400">{latencyMs.toFixed(0)}ms</span>
          <span className="text-slate-600">•</span>
          <span
            className={`px-2 py-0.5 rounded ${
              faithfulness >= 0.5
                ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20'
                : 'bg-amber-500/10 text-amber-400 border border-amber-500/20'
            }`}
          >
            Faithfulness: {(faithfulness * 100).toFixed(0)}%
          </span>
          {abstained && (
            <span className="bg-rose-500/10 text-rose-400 border border-rose-500/20 px-2 py-0.5 rounded">
              Abstained
            </span>
          )}
          {expanded ? (
            <ChevronUp className="w-3.5 h-3.5 text-slate-400" />
          ) : (
            <ChevronDown className="w-3.5 h-3.5 text-slate-400" />
          )}
        </div>
      </button>

      {expanded && (
        <div className="px-4 pb-3.5 pt-2.5 border-t border-slate-800 space-y-2.5">
          {trace.map((step, idx) => (
            <div key={idx} className="flex items-start space-x-3 text-xs">
              <div className="mt-0.5 p-1 rounded bg-slate-800 border border-slate-700/80">
                {getStepIcon(step.step)}
              </div>
              <div className="flex-1 space-y-0.5 min-w-0">
                <div className="flex items-center justify-between">
                  <span className="font-mono text-slate-300 uppercase tracking-wide text-[11px] font-semibold">
                    {step.step}
                  </span>
                  <span className="text-[10px] text-slate-500 font-mono">
                    +{step.timestamp_ms.toFixed(1)}ms
                  </span>
                </div>
                <p className="text-slate-400 font-mono text-[11px] break-words leading-relaxed">
                  {step.detail}
                </p>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
