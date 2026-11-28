import React, { useState, useEffect } from 'react';
import { api } from '../services/api';
import { CitationDTO } from '../types';
import { CitationCard } from '../components/common/CitationCard';
import { LoadingState } from '../components/common/LoadingState';
import { EmptyState } from '../components/common/EmptyState';
import {
  FileCheck2,
  Search,
  Filter,
  ShieldCheck,
  CheckCircle2,
  AlertCircle,
  FileText,
} from 'lucide-react';

export const EvidencePage: React.FC = () => {
  const [evidenceList, setEvidenceList] = useState<any[]>([]);
  const [filterStatus, setFilterStatus] = useState<string>('ALL');
  const [searchQuote, setSearchQuote] = useState<string>('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    loadEvidence();
  }, [filterStatus]);

  const loadEvidence = async () => {
    setLoading(true);
    setError(null);
    try {
      const records = await api.listEvidenceVerifications(
        filterStatus === 'ALL' ? undefined : filterStatus
      );
      setEvidenceList(records || []);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const filtered = evidenceList.filter((ev) => {
    if (!searchQuote) return true;
    return (
      (ev.quoted_text || '').toLowerCase().includes(searchQuote.toLowerCase()) ||
      (ev.source_document_id || '').toLowerCase().includes(searchQuote.toLowerCase())
    );
  });

  return (
    <div className="space-y-6 max-w-7xl mx-auto pb-12">
      {/* Header */}
      <div>
        <h2 className="text-xl font-bold text-slate-900 tracking-tight">Evidence and Citation Explorer</h2>
        <p className="text-xs text-slate-500 mt-1">
          Inspect character-exact quotes, source document chunks, and Layer 5 validation verification statuses.
        </p>
      </div>

      {/* Search & Filter Bar */}
      <div className="flex flex-wrap items-center gap-3 bg-white p-3 rounded-xl border border-slate-200 text-xs shadow-sm">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
          <input
            type="text"
            placeholder="Search verbatim quotes or source document IDs..."
            value={searchQuote}
            onChange={(e) => setSearchQuote(e.target.value)}
            className="w-full pl-8 pr-3 py-1.5 bg-slate-50 border border-slate-200 rounded-lg text-slate-700 placeholder:text-slate-400 focus:outline-none"
          />
        </div>

        <select
          value={filterStatus}
          onChange={(e) => setFilterStatus(e.target.value)}
          className="bg-slate-50 border border-slate-200 rounded-lg px-3 py-1.5 text-slate-700 focus:outline-none"
        >
          <option value="ALL">All Verification Statuses</option>
          <option value="VERIFIED_EXACT">Verified Exact Match</option>
          <option value="NORMALIZED_MATCH">Normalized Match</option>
          <option value="OFFSET_MISMATCH">Offset Mismatch</option>
          <option value="UNVERIFIABLE">Unverifiable</option>
        </select>
      </div>

      {loading ? (
        <LoadingState message="Loading evidence verification records..." />
      ) : error ? (
        <div className="p-6 bg-rose-50 border border-rose-200 rounded-xl text-rose-800 text-xs">
          Failed to load evidence: {error}
        </div>
      ) : filtered.length === 0 ? (
        <EmptyState
          title="No Evidence Records Found"
          description="No evidence verification records match your active search terms and filters."
          icon={<FileCheck2 className="w-8 h-8 text-slate-400" />}
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {filtered.map((ev, idx) => {
            const cit: CitationDTO = {
              record_id: ev.id,
              source_document_id: ev.source_document_id,
              source_chunk_id: ev.source_chunk_id,
              quoted_text: ev.quoted_text || 'No quote extracted.',
              exact_match: ev.exact_match,
              verification_status: ev.verification_status,
            };
            return (
              <div key={idx} className="h-full">
                <CitationCard citation={cit} index={idx} />
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
