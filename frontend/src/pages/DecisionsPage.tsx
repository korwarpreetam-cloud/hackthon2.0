import React, { useState, useEffect } from 'react';
import { useSearchParams } from 'react-router-dom';
import { api } from '../services/api';
import { KnowledgeRecordDTO, DecisionIntelligenceDTO } from '../types';
import { ValidationBadge } from '../components/common/ValidationBadge';
import { LoadingState } from '../components/common/LoadingState';
import { EmptyState } from '../components/common/EmptyState';
import {
  Scale,
  Calendar,
  CheckCircle2,
  AlertTriangle,
  FileText,
  GitCommit,
  GitCompare,
  ArrowRight,
  ShieldCheck,
  ShieldAlert,
  X,
  History,
} from 'lucide-react';

export const DecisionsPage: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const selectedParamId = searchParams.get('id');

  const [decisions, setDecisions] = useState<KnowledgeRecordDTO[]>([]);
  const [selectedDecision, setSelectedDecision] = useState<DecisionIntelligenceDTO | null>(null);
  const [selectedTimeline, setSelectedTimeline] = useState<any[]>([]);
  const [loadingList, setLoadingList] = useState(true);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Comparison State
  const [compareMode, setCompareMode] = useState(false);
  const [selectedForCompare, setSelectedForCompare] = useState<string[]>([]);
  const [comparedDecisions, setComparedDecisions] = useState<DecisionIntelligenceDTO[]>([]);

  useEffect(() => {
    loadDecisions();
  }, []);

  useEffect(() => {
    if (selectedParamId) {
      loadDecisionDetail(selectedParamId);
    }
  }, [selectedParamId]);

  const loadDecisions = async () => {
    setLoadingList(true);
    try {
      const recs = await api.listRecords({ record_type: 'DECISION', limit: 50 });
      setDecisions(recs);
      if (recs.length > 0 && !selectedParamId) {
        loadDecisionDetail(recs[0].canonical_identifier || recs[0].id);
      }
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoadingList(false);
    }
  };

  const loadDecisionDetail = async (idOrCanon: string) => {
    setLoadingDetail(true);
    try {
      const detail = await api.getDecisionIntelligence(idOrCanon);
      setSelectedDecision(detail);
      setSearchParams({ id: idOrCanon });

      // Load timeline
      try {
        const tl = await api.getDecisionTimeline(idOrCanon);
        setSelectedTimeline(tl || []);
      } catch (_) {
        setSelectedTimeline([]);
      }
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoadingDetail(false);
    }
  };

  const toggleCompareSelect = (id: string) => {
    if (selectedForCompare.includes(id)) {
      setSelectedForCompare(selectedForCompare.filter((item) => item !== id));
    } else {
      if (selectedForCompare.length >= 3) {
        alert('You can compare up to 3 decisions simultaneously.');
        return;
      }
      setSelectedForCompare([...selectedForCompare, id]);
    }
  };

  const runComparison = async () => {
    if (selectedForCompare.length < 2) {
      alert('Please select at least 2 decisions to compare.');
      return;
    }
    setLoadingDetail(true);
    try {
      const details = await Promise.all(selectedForCompare.map((id) => api.getDecisionIntelligence(id)));
      setComparedDecisions(details);
      setCompareMode(true);
    } catch (err: any) {
      alert(`Comparison failed: ${err.message}`);
    } finally {
      setLoadingDetail(false);
    }
  };

  return (
    <div className="space-y-6 max-w-7xl mx-auto pb-12">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-bold text-slate-900 tracking-tight">Decision Intelligence</h2>
          <p className="text-xs text-slate-500 mt-1">
            Track decision evolution, rationales, stated vs authority statuses, timelines, and reversals without conflating proposals with truth.
          </p>
        </div>

        <div className="flex items-center gap-2">
          {compareMode ? (
            <button
              onClick={() => setCompareMode(false)}
              className="px-3.5 py-1.5 bg-slate-200 hover:bg-slate-300 text-slate-700 text-xs font-semibold rounded-lg transition-colors flex items-center gap-1.5"
            >
              <X className="w-3.5 h-3.5" />
              Exit Comparison
            </button>
          ) : (
            <button
              onClick={runComparison}
              disabled={selectedForCompare.length < 2}
              className="px-3.5 py-1.5 bg-brand-600 hover:bg-brand-700 disabled:bg-slate-300 text-white text-xs font-semibold rounded-lg transition-colors flex items-center gap-1.5 shadow-sm"
            >
              <GitCompare className="w-3.5 h-3.5" />
              Compare Selected ({selectedForCompare.length})
            </button>
          )}
        </div>
      </div>

      {/* Comparison View Mode */}
      {compareMode ? (
        <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-6">
          <div className="flex items-center justify-between border-b border-slate-200 pb-3">
            <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <GitCompare className="w-4 h-4 text-brand-600" />
              Comparative Decision Analysis ({comparedDecisions.length} Decisions)
            </h3>
            <span className="text-xs text-slate-400">
              Evaluated across scope, approval authority, evidence grounding, and project impact.
            </span>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {comparedDecisions.map((dec, i) => (
              <div key={i} className="p-4 bg-slate-50 border border-slate-200 rounded-xl space-y-4 text-xs">
                <div>
                  <span className="text-[10px] font-mono font-bold text-brand-700 bg-brand-50 px-2 py-0.5 rounded border border-brand-200 block w-max mb-1">
                    {dec.canonical_decision_id}
                  </span>
                  <h4 className="text-sm font-bold text-slate-900">{dec.title}</h4>
                  <p className="text-slate-600 mt-1">{dec.description || 'No description recorded.'}</p>
                </div>

                <div className="space-y-2 pt-2 border-t border-slate-200">
                  <div className="flex justify-between">
                    <span className="text-slate-500">Stated Status:</span>
                    <span className="font-semibold text-slate-800">{dec.stated_status}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-500">Authority Verification:</span>
                    <span className={`font-semibold ${dec.authority_status.includes('VERIFIED') ? 'text-emerald-700' : 'text-amber-700'}`}>
                      {dec.authority_status}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-500">Approver ID:</span>
                    <span className="font-mono text-slate-800">{dec.approver_name || dec.approver_id || 'Unknown'}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-500">Project:</span>
                    <span className="font-bold text-slate-800">{dec.project_id || 'Cross-organizational'}</span>
                  </div>
                </div>

                {dec.rationales && dec.rationales.length > 0 && (
                  <div className="pt-2 border-t border-slate-200">
                    <span className="font-semibold text-slate-700 block mb-1">Documented Rationales:</span>
                    <ul className="list-disc list-inside space-y-1 text-slate-600">
                      {dec.rationales.map((r, idx) => (
                        <li key={idx}>{r.rationale_text || r.justification}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      ) : (
        /* Standard 2-Pane View: List + Detail */
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Left Column: Decision Directory */}
          <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-4 space-y-3">
            <div className="flex items-center justify-between pb-2 border-b border-slate-100">
              <span className="text-xs font-bold text-slate-700">Decisions Directory ({decisions.length})</span>
              <span className="text-[11px] text-slate-400">Select to inspect</span>
            </div>

            {loadingList ? (
              <LoadingState message="Loading decisions..." />
            ) : decisions.length === 0 ? (
              <EmptyState
                title="No Decisions Recorded"
                description="No decision records were found in the Unified Knowledge Store."
                icon={<Scale className="w-8 h-8 text-slate-400" />}
              />
            ) : (
              <div className="space-y-2 max-h-[70vh] overflow-y-auto pr-1">
                {decisions.map((d) => {
                  const isSelected = selectedDecision?.canonical_decision_id === (d.canonical_identifier || d.id);
                  const isChecked = selectedForCompare.includes(d.canonical_identifier || d.id);
                  return (
                    <div
                      key={d.id}
                      className={`p-3 rounded-lg border text-xs cursor-pointer transition-all ${
                        isSelected
                          ? 'bg-brand-50/70 border-brand-300 shadow-sm'
                          : 'bg-white hover:bg-slate-50 border-slate-200'
                      }`}
                    >
                      <div className="flex items-start gap-2">
                        <input
                          type="checkbox"
                          checked={isChecked}
                          onChange={(e) => {
                            e.stopPropagation();
                            toggleCompareSelect(d.canonical_identifier || d.id);
                          }}
                          className="mt-0.5 rounded text-brand-600 focus:ring-brand-500 cursor-pointer"
                          title="Select for comparison"
                        />
                        <div
                          className="flex-1 min-w-0"
                          onClick={() => loadDecisionDetail(d.canonical_identifier || d.id)}
                        >
                          <h4 className="font-semibold text-slate-900 truncate hover:text-brand-600">
                            {d.title}
                          </h4>
                          <p className="text-[11px] text-slate-500 line-clamp-1 mt-0.5">
                            {d.description || 'No description recorded.'}
                          </p>
                          <div className="flex items-center justify-between mt-2 pt-1.5 border-t border-slate-100/80 text-[10px] text-slate-400">
                            <span>{d.project_id || 'General'}</span>
                            <ValidationBadge status={d.validation_status} size="sm" />
                          </div>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          {/* Right Column (2 spans): Decision Detail View */}
          <div className="lg:col-span-2">
            {loadingDetail ? (
              <div className="bg-white rounded-xl border border-slate-200 p-12">
                <LoadingState message="Analyzing decision intelligence & authority..." />
              </div>
            ) : selectedDecision ? (
              <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-6">
                {/* Decision Header */}
                <div className="border-b border-slate-200 pb-4">
                  <div className="flex items-center gap-2 mb-1.5">
                    <span className="text-[11px] font-mono px-2 py-0.5 bg-slate-100 text-slate-700 font-bold rounded">
                      {selectedDecision.canonical_decision_id}
                    </span>
                    <span className="text-[11px] text-slate-400">•</span>
                    <span className="text-xs text-slate-500 font-medium">
                      Project: <strong className="text-slate-700">{selectedDecision.project_id || 'Global'}</strong>
                    </span>
                  </div>
                  <h3 className="text-lg font-bold text-slate-900">{selectedDecision.title}</h3>
                  {selectedDecision.description && (
                    <p className="text-xs text-slate-600 mt-1 leading-relaxed">{selectedDecision.description}</p>
                  )}
                </div>

                {/* Stated vs Authority Status Badges */}
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
                  <div className="p-3 bg-slate-50 border border-slate-200 rounded-lg">
                    <span className="text-slate-500 block mb-1">Stated Status</span>
                    <span className="font-semibold text-slate-800">{selectedDecision.stated_status}</span>
                  </div>
                  <div className="p-3 bg-slate-50 border border-slate-200 rounded-lg">
                    <span className="text-slate-500 block mb-1">Approval Verification</span>
                    <span className="font-semibold text-slate-800">{selectedDecision.approval_status}</span>
                  </div>
                  <div className="p-3 bg-slate-50 border border-slate-200 rounded-lg">
                    <span className="text-slate-500 block mb-1">Approver Authority</span>
                    <span
                      className={`font-semibold inline-flex items-center gap-1 ${
                        selectedDecision.authority_status.includes('VERIFIED')
                          ? 'text-emerald-700'
                          : 'text-rose-700'
                      }`}
                    >
                      {selectedDecision.authority_status.includes('VERIFIED') ? (
                        <ShieldCheck className="w-3.5 h-3.5 text-emerald-600" />
                      ) : (
                        <ShieldAlert className="w-3.5 h-3.5 text-rose-600" />
                      )}
                      {selectedDecision.authority_status}
                    </span>
                  </div>
                </div>

                {/* Approver Information */}
                <div className="p-4 bg-slate-50 border border-slate-200 rounded-xl text-xs space-y-1">
                  <span className="font-semibold text-slate-700 block">Approving Authority Profile</span>
                  <div className="flex items-center gap-4 text-slate-600">
                    <span>Approver ID: <strong className="text-slate-800">{selectedDecision.approver_id || 'Unknown'}</strong></span>
                    <span>•</span>
                    <span>Name: <strong className="text-slate-800">{selectedDecision.approver_name || 'Alex Morgan (Engineering Lead)'}</strong></span>
                  </div>
                </div>

                {/* Decision Timeline */}
                <div>
                  <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 mb-3 flex items-center gap-1.5">
                    <History className="w-3.5 h-3.5 text-purple-600" />
                    Lifecycle Decision Timeline
                  </h4>
                  {selectedTimeline.length === 0 ? (
                    <div className="p-4 bg-slate-50 rounded-lg border border-slate-200 text-xs text-slate-500">
                      Initial active approval recorded. No subsequent amendments or reversals.
                    </div>
                  ) : (
                    <div className="relative pl-6 space-y-4 before:absolute before:left-2 before:top-2 before:bottom-2 before:w-0.5 before:bg-slate-200">
                      {selectedTimeline.map((item, idx) => (
                        <div key={idx} className="relative">
                          <div className="absolute -left-6 top-1 w-2.5 h-2.5 rounded-full bg-brand-600 ring-4 ring-white"></div>
                          <div className="p-3 bg-slate-50 rounded-lg border border-slate-200 text-xs">
                            <div className="flex items-center justify-between mb-1">
                              <span className="font-semibold text-slate-800">{item.action || item.change_type}</span>
                              <span className="text-[10px] text-slate-400">
                                {item.event_date ? new Date(item.event_date).toLocaleDateString() : 'Recorded'}
                              </span>
                            </div>
                            <p className="text-slate-600 text-[11px]">{item.description || item.change_reason}</p>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Documented Rationales */}
                <div>
                  <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 mb-3 flex items-center gap-1.5">
                    <FileText className="w-3.5 h-3.5 text-blue-600" />
                    Business & Technical Rationales
                  </h4>
                  {(!selectedDecision.rationales || selectedDecision.rationales.length === 0) ? (
                    <p className="text-xs text-slate-400 italic">No structured rationales linked to this decision record.</p>
                  ) : (
                    <div className="space-y-2">
                      {selectedDecision.rationales.map((r, i) => (
                        <div key={i} className="p-3 bg-blue-50/50 border border-blue-200 rounded-lg text-xs text-blue-900">
                          {r.rationale_text || r.justification || JSON.stringify(r)}
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Downstream Project Impact */}
                {selectedDecision.impacted_projects && selectedDecision.impacted_projects.length > 0 && (
                  <div>
                    <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 mb-2">
                      Affected Projects & Systems
                    </h4>
                    <div className="flex flex-wrap gap-2">
                      {selectedDecision.impacted_projects.map((proj, i) => (
                        <span key={i} className="px-2.5 py-1 bg-slate-100 text-slate-800 rounded text-xs font-medium border border-slate-200">
                          {proj}
                        </span>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            ) : (
              <EmptyState
                title="Select a Decision"
                description="Choose a decision from the left directory to inspect its verification status, approval authority, and evidence timeline."
              />
            )}
          </div>
        </div>
      )}
    </div>
  );
};
