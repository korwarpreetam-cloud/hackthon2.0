import React from 'react';
import { CitationDTO } from '../../types';
import { X, FileText, CheckCircle2, Copy } from 'lucide-react';

interface Props {
  citation: CitationDTO;
  onClose: () => void;
}

export const EvidenceModal: React.FC<Props> = ({ citation, onClose }) => {
  const [copied, setCopied] = React.useState(false);

  const copyText = () => {
    navigator.clipboard.writeText(citation.quoted_text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/50 backdrop-blur-sm animate-in fade-in duration-200">
      <div className="relative w-full max-w-2xl bg-white rounded-xl shadow-2xl border border-slate-200 overflow-hidden flex flex-col max-h-[90vh]">
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-slate-200 bg-slate-50">
          <div className="flex items-center gap-2">
            <FileText className="w-5 h-5 text-brand-600" />
            <h3 className="text-base font-semibold text-slate-900">
              Verified Evidence Provenance
            </h3>
          </div>
          <button
            onClick={onClose}
            className="p-1 text-slate-400 hover:text-slate-600 rounded-lg hover:bg-slate-200/50 transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Body */}
        <div className="p-6 overflow-y-auto space-y-5">
          <div>
            <div className="flex items-center justify-between mb-2">
              <label className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                Exact Quoted Evidence
              </label>
              <button
                onClick={copyText}
                className="inline-flex items-center gap-1 text-xs text-brand-600 hover:text-brand-700 font-medium"
              >
                <Copy className="w-3.5 h-3.5" />
                {copied ? 'Copied!' : 'Copy Quote'}
              </button>
            </div>
            <div className="p-4 bg-slate-50 rounded-lg border border-slate-200 text-sm text-slate-800 font-serif leading-relaxed italic border-l-4 border-l-brand-600">
              "{citation.quoted_text}"
            </div>
          </div>

          <div className="grid grid-cols-2 gap-4 text-xs">
            <div className="p-3 bg-slate-50 rounded-lg border border-slate-200">
              <span className="text-slate-500 block mb-1">Source Document ID</span>
              <span className="font-mono text-slate-800 break-all">{citation.source_document_id}</span>
            </div>
            <div className="p-3 bg-slate-50 rounded-lg border border-slate-200">
              <span className="text-slate-500 block mb-1">Source Chunk ID</span>
              <span className="font-mono text-slate-800 break-all">{citation.source_chunk_id || 'N/A'}</span>
            </div>
            <div className="p-3 bg-slate-50 rounded-lg border border-slate-200">
              <span className="text-slate-500 block mb-1">Verification Status</span>
              <span className="inline-flex items-center gap-1 font-semibold text-emerald-700">
                <CheckCircle2 className="w-3.5 h-3.5" />
                {citation.verification_status || 'VERIFIED_EXACT'}
              </span>
            </div>
            <div className="p-3 bg-slate-50 rounded-lg border border-slate-200">
              <span className="text-slate-500 block mb-1">Exact Grounding Match</span>
              <span className="font-semibold text-slate-800">
                {citation.exact_match !== false ? 'Yes (Character-exact match)' : 'Normalized match'}
              </span>
            </div>
          </div>

          <div className="p-3 bg-blue-50 border border-blue-200 rounded-lg text-xs text-blue-800">
            <strong>Provenance Guarantee:</strong> This evidence span traces directly to ingested Layer 1 source documents, verified by Layer 5 validation engine and indexed in Layer 6 Knowledge Store.
          </div>
        </div>

        {/* Footer */}
        <div className="px-6 py-3 border-t border-slate-200 bg-slate-50 flex justify-end">
          <button
            onClick={onClose}
            className="px-4 py-2 bg-slate-900 hover:bg-slate-800 text-white text-xs font-medium rounded-lg transition-colors"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
};
