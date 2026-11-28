import React, { useState } from 'react';
import { FileText, ShieldCheck, ExternalLink, Hash, Bookmark } from 'lucide-react';
import { EvidenceModal } from './EvidenceModal';

interface Props {
  documentId?: string | null;
  documentName?: string | null;
  chunkId?: string | null;
  pageNumber?: number | null;
  charOffsets?: { start: number; end: number } | null;
  exactQuote?: string | null;
  verificationStatus?: string;
  versionNumber?: number;
  highlightTerms?: string[];
  onNavigateSource?: (documentId: string) => void;
}

export const EvidenceCitationCard: React.FC<Props> = ({
  documentId,
  documentName,
  chunkId,
  pageNumber,
  charOffsets,
  exactQuote,
  verificationStatus = 'VERIFIED',
  versionNumber = 1,
  highlightTerms = [],
  onNavigateSource,
}) => {
  const [modalOpen, setModalOpen] = useState(false);

  const docTitle = documentName || (documentId ? `Document: ${documentId.slice(0, 16)}...` : 'Original Source Document');
  const quote = exactQuote || 'Direct supporting text excerpt from verified document chunk.';

  // Highlight matching terms in quote
  const renderHighlightedQuote = () => {
    if (!highlightTerms.length) return quote;
    try {
      const escaped = highlightTerms.map(t => t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|');
      const regex = new RegExp(`(${escaped})`, 'gi');
      const parts = quote.split(regex);
      return parts.map((part, i) =>
        highlightTerms.some(t => t.toLowerCase() === part.toLowerCase()) ? (
          <mark key={i} className="bg-amber-100 text-amber-900 px-0.5 rounded font-semibold">
            {part}
          </mark>
        ) : (
          part
        )
      );
    } catch {
      return quote;
    }
  };

  return (
    <>
      <div className="border border-slate-200 bg-slate-50/80 hover:bg-slate-100/70 rounded-lg p-3.5 transition-all text-xs">
        <div className="flex items-start justify-between gap-2 mb-2">
          <div className="flex items-center gap-2 min-w-0">
            <div className="p-1.5 bg-blue-100/80 text-blue-700 rounded shrink-0">
              <FileText className="w-3.5 h-3.5" />
            </div>
            <div className="min-w-0">
              <h4 className="font-semibold text-slate-800 truncate" title={docTitle}>
                {docTitle}
              </h4>
              <div className="flex items-center gap-2 text-[10px] text-slate-400 mt-0.5">
                {pageNumber && <span>Page {pageNumber}</span>}
                <span>v{versionNumber}</span>
                {charOffsets && (
                  <span className="font-mono">
                    [{charOffsets.start}:{charOffsets.end}]
                  </span>
                )}
              </div>
            </div>
          </div>

          <div className="flex items-center gap-1.5 shrink-0">
            <span
              className={`inline-flex items-center gap-1 text-[10px] font-medium px-2 py-0.5 rounded-full border ${
                verificationStatus === 'VERIFIED' || verificationStatus === 'SUPPORTED'
                  ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                  : 'bg-amber-50 text-amber-700 border-amber-200'
              }`}
            >
              <ShieldCheck className="w-3 h-3" />
              {verificationStatus}
            </span>

            {documentId && (
              <button
                type="button"
                onClick={() => (onNavigateSource ? onNavigateSource(documentId) : setModalOpen(true))}
                className="p-1 text-slate-400 hover:text-blue-600 transition-colors"
                title="View original evidence source"
              >
                <ExternalLink className="w-3.5 h-3.5" />
              </button>
            )}
          </div>
        </div>

        {/* Supporting Quote */}
        <div className="bg-white p-2.5 rounded border border-slate-200/60 shadow-xs font-serif italic text-slate-700 leading-relaxed text-[11px]">
          "{renderHighlightedQuote()}"
        </div>

        {chunkId && (
          <div className="flex items-center justify-between text-[10px] text-slate-400 mt-2 pt-1 border-t border-slate-200/50">
            <span className="flex items-center gap-1">
              <Hash className="w-3 h-3" /> Chunk {chunkId.slice(0, 16)}...
            </span>
            <button
              type="button"
              onClick={() => setModalOpen(true)}
              className="text-blue-600 hover:underline flex items-center gap-1"
            >
              <Bookmark className="w-3 h-3" /> Inspect Offsets
            </button>
          </div>
        )}
      </div>

      {modalOpen && (
        <EvidenceModal
          citation={{
            record_id: documentId || 'unknown',
            source_document_id: documentId || 'unknown',
            source_chunk_id: chunkId,
            quoted_text: exactQuote || '',
            verification_status: verificationStatus,
          }}
          onClose={() => setModalOpen(false)}
        />
      )}
    </>
  );
};
