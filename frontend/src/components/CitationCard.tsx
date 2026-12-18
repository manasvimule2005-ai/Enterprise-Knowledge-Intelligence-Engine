import React, { useState } from 'react';
import { ChevronDown, ChevronUp, FileText, ExternalLink } from 'lucide-react';
import { Citation } from '../api/client';

interface CitationCardProps {
  citation: Citation;
  index: number;
}

export const CitationCard: React.FC<CitationCardProps> = ({ citation, index }) => {
  const [expanded, setExpanded] = useState(false);

  return (
    <div className="border border-slate-800 bg-slate-800/40 rounded-lg p-3 hover:border-slate-700 transition text-xs">
      <div
        className="flex items-center justify-between cursor-pointer"
        onClick={() => setExpanded(!expanded)}
      >
        <div className="flex items-center space-x-2 min-w-0">
          <span className="w-5 h-5 rounded bg-blue-500/10 text-blue-400 border border-blue-500/20 flex items-center justify-center font-mono font-semibold text-[10px] flex-shrink-0">
            [{index + 1}]
          </span>
          <span className="font-medium text-slate-200 truncate max-w-[220px]">
            {citation.filename || citation.heading || citation.document_id || 'Document chunk'}
          </span>
          <span className="font-mono text-[10px] text-blue-300 bg-blue-500/10 border border-blue-500/20 px-1.5 py-0.5 rounded flex-shrink-0">
            Page {citation.page_number ?? 1}
          </span>
        </div>
        <div className="flex items-center space-x-2">
          <span className="font-mono text-[10px] text-slate-400 bg-slate-800 px-1.5 py-0.5 rounded">
            score: {citation.score.toFixed(3)}
          </span>
          {expanded ? (
            <ChevronUp className="w-3.5 h-3.5 text-slate-400" />
          ) : (
            <ChevronDown className="w-3.5 h-3.5 text-slate-400" />
          )}
        </div>
      </div>

      {expanded && (
        <div className="mt-2.5 pt-2.5 border-t border-slate-700/50 space-y-1.5">
          <p className="text-slate-300 leading-relaxed font-sans text-xs bg-slate-900/60 p-2.5 rounded border border-slate-800/80">
            {citation.text}
          </p>
          <div className="flex items-center justify-between text-[10px] text-slate-500 font-mono">
            <span>File: {citation.filename || citation.document_id}</span>
            <span>Page {citation.page_number ?? 1} • Chunk {citation.chunk_index}</span>
          </div>
        </div>
      )}
    </div>
  );
};
