import React, { useState } from 'react';
import { CitationDTO } from '../../types';
import { FileText, ExternalLink, ShieldCheck } from 'lucide-react';
import { EvidenceModal } from './EvidenceModal';

interface Props {
  citation: CitationDTO;
  index?: number;
}

export const CitationCard: React.FC<Props> = ({ citation, index }) => {
  const [modalOpen, setModalOpen] = useState(false);

  return (
    <>
      <div
        onClick={() => setModalOpen(true)}
        className="group relative flex items-start gap-3 p-3 bg-white hover:bg-slate-50 border border-slate-200 rounded-lg cursor-pointer transition-all shadow-sm hover:shadow"
      >
        <div className="p-2 bg-brand-50 text-brand-600 rounded-md shrink-0 group-hover:bg-brand-100 transition-colors">
          <FileText className="w-4 h-4" />
        </div>
        <div className="flex-1 min-w-0">
          <div className="flex items-center justify-between gap-2 mb-1">
            <span className="text-xs font-semibold text-slate-700 truncate">
              {index !== undefined ? `[${index + 1}] ` : ''}Doc: {citation.source_document_id.slice(0, 14)}...
            </span>
            <span className="inline-flex items-center gap-1 text-[10px] font-medium px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200">
              <ShieldCheck className="w-3 h-3" />
              {citation.verification_status || 'VERIFIED'}
            </span>
          </div>
          <p className="text-xs text-slate-600 line-clamp-2 italic font-serif">
            "{citation.quoted_text}"
          </p>
          {citation.source_chunk_id && (
            <span className="text-[10px] text-slate-400 block mt-1">
              Chunk: {citation.source_chunk_id}
            </span>
          )}
        </div>
        <ExternalLink className="w-3.5 h-3.5 text-slate-400 group-hover:text-brand-600 shrink-0 self-center" />
      </div>

      {modalOpen && (
        <EvidenceModal
          citation={citation}
          onClose={() => setModalOpen(false)}
        />
      )}
    </>
  );
};
