import React, { useState, useEffect, useMemo } from 'react';
import { useSearchParams } from 'react-router-dom';
import { api } from '../services/api';
import {
  DecisionListItemDTO,
  DecisionDetailResponseDTO,
  DecisionDashboardMetricsDTO,
  DecisionHistoryItemDTO,
  DecisionEvidenceItemDTO,
  DecisionComparisonResponseDTO,
} from '../types';
import { LoadingState } from '../components/common/LoadingState';
import { EmptyState } from '../components/common/EmptyState';
import {
  Scale,
  Calendar,
  CheckCircle2,
  AlertTriangle,
  FileText,
  GitCompare,
  ArrowRight,
  ShieldCheck,
  ShieldAlert,
  ShieldQuestion,
  X,
  History,
  Search,
  Filter,
  DollarSign,
  UserCheck,
  UserX,
  Clock,
  Ban,
  RefreshCw,
  ExternalLink,
  ChevronRight,
  Eye,
  CheckCircle,
  XCircle,
  HelpCircle,
  FileCheck,
} from 'lucide-react';

export const DecisionsPage: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const selectedParamId = searchParams.get('id');

  // Core State
  const [decisions, setDecisions] = useState<DecisionListItemDTO[]>([]);
  const [metrics, setMetrics] = useState<DecisionDashboardMetricsDTO | null>(null);
  const [selectedDecision, setSelectedDecision] = useState<DecisionDetailResponseDTO | null>(null);
  const [loadingList, setLoadingList] = useState(true);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Filters
  const [searchTerm, setSearchTerm] = useState('');
  const [statusFilter, setStatusFilter] = useState<string>('ALL');
  const [authorityFilter, setAuthorityFilter] = useState<string>('ALL');
  const [requiresReviewOnly, setRequiresReviewOnly] = useState(false);

  // Comparison State
  const [compareMode, setCompareMode] = useState(false);
  const [selectedForCompare, setSelectedForCompare] = useState<string[]>([]);
  const [comparisonResult, setComparisonResult] = useState<DecisionComparisonResponseDTO | null>(null);

  // Action Modals State
  const [showTransitionModal, setShowTransitionModal] = useState(false);
  const [transitionTargetStatus, setTransitionTargetStatus] = useState('APPROVED');
  const [transitionReason, setTransitionReason] = useState('');
  const [transitionActor, setTransitionActor] = useState('dept_head_01');
  const [transitionAmount, setTransitionAmount] = useState<string>('');
  const [transitionConditions, setTransitionConditions] = useState<string>('');
  const [actionLoading, setActionLoading] = useState(false);

  const [showReviewModal, setShowReviewModal] = useState(false);
  const [reviewAction, setReviewAction] = useState<'CONFIRM' | 'REJECT' | 'MARK_UNKNOWN' | 'RESOLVE_CONFLICT'>('CONFIRM');
  const [reviewReason, setReviewReason] = useState('');
  const [reviewNotes, setReviewNotes] = useState('');
  const [reviewerId, setReviewerId] = useState('compliance_officer_01');

  useEffect(() => {
    loadData();
  }, [statusFilter, authorityFilter, requiresReviewOnly]);

  useEffect(() => {
    if (selectedParamId) {
      loadDecisionDetail(selectedParamId);
    }
  }, [selectedParamId]);

  const loadData = async () => {
    setLoadingList(true);
    setError(null);
    try {
      const [metricsData, listData] = await Promise.all([
        api.getDecisionMetrics().catch(() => null),
        api.listDecisions({
          status: statusFilter === 'ALL' ? undefined : statusFilter,
          authority_status: authorityFilter === 'ALL' ? undefined : authorityFilter,
          requires_human_review: requiresReviewOnly ? true : undefined,
          search: searchTerm.trim() || undefined,
          limit: 100,
        }),
      ]);

      setMetrics(metricsData);
      setDecisions(listData);

      if (listData.length > 0 && !selectedParamId) {
        loadDecisionDetail(listData[0].id);
      }
    } catch (err: any) {
      setError(err.message || 'Failed to load decisions');
    } finally {
      setLoadingList(false);
    }
  };

  const loadDecisionDetail = async (id: string) => {
    setLoadingDetail(true);
    try {
      const detail = await api.getDecisionDetail(id);
      setSelectedDecision(detail);
      setSearchParams({ id });
    } catch (err: any) {
      setError(err.message || 'Failed to load decision detail');
    } finally {
      setLoadingDetail(false);
    }
  };

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    loadData();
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
      const res = await api.compareDecisions(selectedForCompare);
      setComparisonResult(res);
      setCompareMode(true);
    } catch (err: any) {
      alert(`Comparison failed: ${err.message}`);
    } finally {
      setLoadingDetail(false);
    }
  };

  const handleTransitionSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedDecision) return;
    setActionLoading(true);
    try {
      const conditionsList = transitionConditions
        .split('\n')
        .map((c) => c.trim())
        .filter(Boolean);

      const updated = await api.transitionDecision(selectedDecision.id, {
        target_status: transitionTargetStatus,
        reason: transitionReason,
        actor_id: transitionActor,
        approved_amount: transitionAmount ? parseFloat(transitionAmount) : undefined,
        conditions: conditionsList.length > 0 ? conditionsList : undefined,
      });

      setSelectedDecision(updated);
      setShowTransitionModal(false);
      setTransitionReason('');
      setTransitionAmount('');
      setTransitionConditions('');
      loadData();
    } catch (err: any) {
      alert(`Transition failed: ${err.message}`);
    } finally {
      setActionLoading(false);
    }
  };

  const handleReviewSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedDecision) return;
    setActionLoading(true);
    try {
      const updated = await api.reviewDecision(selectedDecision.id, {
        action: reviewAction,
        reason: reviewReason,
        reviewer_id: reviewerId,
        resolution_notes: reviewNotes || undefined,
      });

      setSelectedDecision(updated);
      setShowReviewModal(false);
      setReviewReason('');
      setReviewNotes('');
      loadData();
    } catch (err: any) {
      alert(`Review resolution failed: ${err.message}`);
    } finally {
      setActionLoading(false);
    }
  };

  // Status Badge Colors & Styling
  const getStatusBadge = (status: string) => {
    switch (status) {
      case 'APPROVED':
        return {
          bg: 'bg-emerald-50 text-emerald-700 border-emerald-200',
          dot: 'bg-emerald-500',
          label: 'Approved',
        };
      case 'PROPOSED':
        return {
          bg: 'bg-blue-50 text-blue-700 border-blue-200',
          dot: 'bg-blue-500',
          label: 'Proposed',
        };
      case 'UNDER_REVIEW':
        return {
          bg: 'bg-amber-50 text-amber-700 border-amber-200',
          dot: 'bg-amber-500',
          label: 'Under Review',
        };
      case 'CONDITIONALLY_APPROVED':
        return {
          bg: 'bg-teal-50 text-teal-700 border-teal-200',
          dot: 'bg-teal-500',
          label: 'Conditional',
        };
      case 'REJECTED':
        return {
          bg: 'bg-rose-50 text-rose-700 border-rose-200',
          dot: 'bg-rose-500',
          label: 'Rejected',
        };
      case 'REVOKED':
        return {
          bg: 'bg-purple-50 text-purple-700 border-purple-200',
          dot: 'bg-purple-500',
          label: 'Revoked',
        };
      case 'SUPERSEDED':
        return {
          bg: 'bg-slate-100 text-slate-600 border-slate-300',
          dot: 'bg-slate-400',
          label: 'Superseded',
        };
      case 'IMPLEMENTED':
        return {
          bg: 'bg-indigo-50 text-indigo-700 border-indigo-200',
          dot: 'bg-indigo-500',
          label: 'Implemented',
        };
      default:
        return {
          bg: 'bg-slate-50 text-slate-600 border-slate-200',
          dot: 'bg-slate-400',
          label: status,
        };
    }
  };

  const getAuthorityBadge = (authStatus: string) => {
    if (authStatus === 'AUTHORIZED_APPROVER') {
      return (
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium bg-emerald-50 text-emerald-700 border border-emerald-200">
          <ShieldCheck className="w-3 h-3 text-emerald-600" />
          Authorized Approver
        </span>
      );
    } else if (authStatus === 'APPROVAL_LIMITS_EXCEEDED') {
      return (
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium bg-rose-50 text-rose-700 border border-rose-200">
          <ShieldAlert className="w-3 h-3 text-rose-600" />
          Limits Exceeded
        </span>
      );
    } else if (authStatus === 'UNAUTHORIZED_PERSON') {
      return (
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium bg-rose-50 text-rose-700 border border-rose-200">
          <UserX className="w-3 h-3 text-rose-600" />
          Unauthorized Person
        </span>
      );
    } else {
      return (
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium bg-amber-50 text-amber-700 border border-amber-200">
          <ShieldQuestion className="w-3 h-3 text-amber-600" />
          {authStatus.replace(/_/g, ' ')}
        </span>
      );
    }
  };

  const getEvidenceTypeBadge = (classification: string) => {
    switch (classification) {
      case 'APPROVAL_EVIDENCE':
        return <span className="px-2 py-0.5 rounded text-[10px] font-semibold bg-emerald-100 text-emerald-800">Approval Evidence</span>;
      case 'PROPOSAL_EVIDENCE':
        return <span className="px-2 py-0.5 rounded text-[10px] font-semibold bg-blue-100 text-blue-800">Proposal Evidence</span>;
      case 'REVOCATION_EVIDENCE':
        return <span className="px-2 py-0.5 rounded text-[10px] font-semibold bg-purple-100 text-purple-800">Revocation Evidence</span>;
      case 'REJECTION_EVIDENCE':
        return <span className="px-2 py-0.5 rounded text-[10px] font-semibold bg-rose-100 text-rose-800">Rejection Evidence</span>;
      case 'CONTRADICTING_EVIDENCE':
        return <span className="px-2 py-0.5 rounded text-[10px] font-semibold bg-amber-100 text-amber-800">Contradicting Evidence</span>;
      case 'IMPLEMENTATION_EVIDENCE':
        return <span className="px-2 py-0.5 rounded text-[10px] font-semibold bg-teal-100 text-teal-800">Implementation Evidence</span>;
      default:
        return <span className="px-2 py-0.5 rounded text-[10px] font-semibold bg-slate-100 text-slate-700">Contextual Evidence</span>;
    }
  };

  return (
    <div className="space-y-6 max-w-7xl mx-auto pb-16">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-2xl font-bold text-slate-900 tracking-tight">Decision Authority & Lifecycle</h1>
            <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-brand-50 text-brand-700 border border-brand-200">
              Feature 02
            </span>
          </div>
          <p className="text-xs text-slate-500 mt-1">
            Deterministic governance separating recommendations and proposals from authorized organizational decisions.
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

          <button
            onClick={() => loadData()}
            className="p-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-600"
            title="Refresh"
          >
            <RefreshCw className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* Metrics Dashboard Cards */}
      {metrics && (
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
          <div className="bg-white p-3.5 rounded-xl border border-slate-200 shadow-sm">
            <span className="text-[11px] font-medium text-slate-500 block">Total Decisions</span>
            <div className="flex items-baseline justify-between mt-1">
              <span className="text-xl font-bold text-slate-900">{metrics.total_decisions}</span>
              <Scale className="w-4 h-4 text-slate-400" />
            </div>
          </div>

          <div className="bg-white p-3.5 rounded-xl border border-slate-200 shadow-sm">
            <span className="text-[11px] font-medium text-slate-500 block">Authorized Approved</span>
            <div className="flex items-baseline justify-between mt-1">
              <span className="text-xl font-bold text-emerald-600">{metrics.approved_decisions}</span>
              <CheckCircle2 className="w-4 h-4 text-emerald-500" />
            </div>
          </div>

          <div className="bg-white p-3.5 rounded-xl border border-slate-200 shadow-sm">
            <span className="text-[11px] font-medium text-slate-500 block">Proposed / Discussion</span>
            <div className="flex items-baseline justify-between mt-1">
              <span className="text-xl font-bold text-blue-600">{metrics.proposed_decisions}</span>
              <Clock className="w-4 h-4 text-blue-500" />
            </div>
          </div>

          <div className="bg-white p-3.5 rounded-xl border border-slate-200 shadow-sm">
            <span className="text-[11px] font-medium text-slate-500 block">Under Review</span>
            <div className="flex items-baseline justify-between mt-1">
              <span className="text-xl font-bold text-amber-600">{metrics.under_review_decisions}</span>
              <AlertTriangle className="w-4 h-4 text-amber-500" />
            </div>
          </div>

          <div className="bg-white p-3.5 rounded-xl border border-slate-200 shadow-sm">
            <span className="text-[11px] font-medium text-slate-500 block">Revoked / Superseded</span>
            <div className="flex items-baseline justify-between mt-1">
              <span className="text-xl font-bold text-purple-600">
                {metrics.revoked_decisions + metrics.superseded_decisions}
              </span>
              <Ban className="w-4 h-4 text-purple-500" />
            </div>
          </div>

          <div className="bg-white p-3.5 rounded-xl border border-slate-200 shadow-sm">
            <span className="text-[11px] font-medium text-slate-500 block">Requires Review</span>
            <div className="flex items-baseline justify-between mt-1">
              <span className="text-xl font-bold text-rose-600">{metrics.requires_human_review_count}</span>
              <ShieldAlert className="w-4 h-4 text-rose-500" />
            </div>
          </div>
        </div>
      )}

      {/* Filter and Search Bar */}
      <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm space-y-3">
        <div className="flex flex-col md:flex-row items-center gap-3">
          <form onSubmit={handleSearchSubmit} className="relative flex-1 w-full">
            <Search className="w-4 h-4 absolute left-3 top-2.5 text-slate-400" />
            <input
              type="text"
              placeholder="Search decisions by title, description, or approver..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              className="w-full pl-9 pr-4 py-1.5 text-xs rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-brand-500"
            />
          </form>

          <div className="flex items-center gap-2 w-full md:w-auto">
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="text-xs px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-slate-700 focus:outline-none focus:ring-2 focus:ring-brand-500"
            >
              <option value="ALL">All Statuses</option>
              <option value="APPROVED">Approved</option>
              <option value="PROPOSED">Proposed</option>
              <option value="UNDER_REVIEW">Under Review</option>
              <option value="CONDITIONALLY_APPROVED">Conditionally Approved</option>
              <option value="REJECTED">Rejected</option>
              <option value="REVOKED">Revoked</option>
              <option value="SUPERSEDED">Superseded</option>
              <option value="IMPLEMENTED">Implemented</option>
            </select>

            <select
              value={authorityFilter}
              onChange={(e) => setAuthorityFilter(e.target.value)}
              className="text-xs px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-slate-700 focus:outline-none focus:ring-2 focus:ring-brand-500"
            >
              <option value="ALL">All Authorities</option>
              <option value="AUTHORIZED_APPROVER">Authorized Approver</option>
              <option value="UNAUTHORIZED_PERSON">Unauthorized Person</option>
              <option value="APPROVAL_LIMITS_EXCEEDED">Limits Exceeded</option>
              <option value="UNKNOWN_AUTHORITY">Unknown Authority</option>
            </select>

            <label className="flex items-center gap-1.5 text-xs font-medium text-slate-600 cursor-pointer select-none whitespace-nowrap pl-2">
              <input
                type="checkbox"
                checked={requiresReviewOnly}
                onChange={(e) => setRequiresReviewOnly(e.target.checked)}
                className="rounded text-brand-600 focus:ring-brand-500"
              />
              Requires Review
            </label>
          </div>
        </div>
      </div>

      {/* Main Content Area: Compare or 2-Pane */}
      {compareMode && comparisonResult ? (
        <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-8">
          {/* Header Summary */}
          <div className="flex flex-wrap items-center justify-between border-b border-slate-200 pb-4 gap-4">
            <div>
              <div className="flex items-center gap-2">
                <GitCompare className="w-5 h-5 text-brand-600" />
                <h3 className="text-base font-bold text-slate-900">
                  Decision & Evidence Comparative Analysis ({comparisonResult.total_compared} Decisions)
                </h3>
              </div>
              <p className="text-xs text-slate-500 mt-1 max-w-3xl">
                {comparisonResult.overall_summary}
              </p>
            </div>
            <button
              onClick={() => setCompareMode(false)}
              className="px-3 py-1.5 bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-semibold rounded-lg transition-colors flex items-center gap-1.5"
            >
              <X className="w-4 h-4" />
              Close Comparison
            </button>
          </div>

          {/* Key Differences Matrix */}
          {comparisonResult.differences.length > 0 && (
            <div className="space-y-3">
              <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-2">
                <Filter className="w-4 h-4 text-purple-600" />
                Key Differences & State Divergences
              </h4>
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                {comparisonResult.differences.map((diff, idx) => (
                  <div key={idx} className="p-3.5 bg-purple-50/50 border border-purple-200 rounded-xl space-y-2 text-xs">
                    <span className="font-bold text-purple-900 block">{diff.label}</span>
                    <p className="text-[11px] text-purple-700">{diff.summary}</p>
                    <div className="space-y-1 pt-1 border-t border-purple-100 text-[11px]">
                      {Object.entries(diff.values).map(([decId, val]) => (
                        <div key={decId} className="flex items-start justify-between gap-2">
                          <span className="font-mono text-slate-500 shrink-0">{decId.slice(0, 14)}:</span>
                          <span className="font-semibold text-slate-800 text-right truncate">{String(val)}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Compared Decisions Cards */}
          <div className="space-y-3">
            <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-2">
              <Scale className="w-4 h-4 text-brand-600" />
              Current State & Grounded Authority
            </h4>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
              {comparisonResult.decisions.map((dec) => {
                const badge = getStatusBadge(dec.lifecycle_status);
                return (
                  <div key={dec.id} className="p-4 bg-slate-50 border border-slate-200 rounded-xl space-y-4 text-xs">
                    <div>
                      <div className="flex items-center justify-between mb-1.5">
                        <span className="text-[10px] font-mono font-bold text-slate-600 bg-white border border-slate-200 px-2 py-0.5 rounded">
                          {dec.id}
                        </span>
                        <span
                          className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold border ${badge.bg}`}
                        >
                          <span className={`w-1.5 h-1.5 rounded-full ${badge.dot}`}></span>
                          {badge.label}
                        </span>
                      </div>
                      <h4 className="text-sm font-bold text-slate-900">{dec.title}</h4>
                      <p className="text-slate-600 mt-1 leading-relaxed">{dec.description}</p>
                    </div>

                    <div className="space-y-2 pt-2 border-t border-slate-200 text-[11px]">
                      <div className="flex justify-between items-center">
                        <span className="text-slate-500">Authority:</span>
                        {getAuthorityBadge(dec.authority_status)}
                      </div>
                      <div className="flex justify-between">
                        <span className="text-slate-500">Decision Maker / Approver:</span>
                        <span className="font-semibold text-slate-800">{dec.approver_name || dec.approver_id || 'None'}</span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-slate-500">Effective Date (Valid Time):</span>
                        <span className="font-mono text-slate-800">{dec.valid_time_label}</span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-slate-500">Recorded In System:</span>
                        <span className="font-mono text-slate-800">{dec.recorded_time_label}</span>
                      </div>
                      {dec.conditions && dec.conditions.length > 0 && (
                        <div className="pt-1 border-t border-slate-100">
                          <span className="text-slate-500 block mb-0.5 font-semibold">Conditions & Constraints:</span>
                          <ul className="list-disc list-inside text-amber-800 space-y-0.5">
                            {dec.conditions.map((c, i) => (
                              <li key={i}>{c}</li>
                            ))}
                          </ul>
                        </div>
                      )}
                    </div>

                    {/* Evidence Grounding */}
                    <div className="pt-2 border-t border-slate-200 space-y-2">
                      <span className="font-bold text-slate-700 block">Supporting Evidence Provenance:</span>
                      {dec.supporting_evidence.map((ev, i) => (
                        <div key={i} className={`p-2.5 rounded-lg border text-[11px] space-y-1 ${
                          ev.is_missing_evidence
                            ? 'bg-amber-50 border-amber-200 text-amber-900'
                            : 'bg-white border-slate-200 text-slate-700'
                        }`}>
                          <div className="flex items-center justify-between">
                            <span className="font-bold truncate">{ev.source_document_name || (ev.is_missing_evidence ? 'Missing Evidence Record' : 'Document Evidence')}</span>
                            <span className={`px-1.5 py-0.2 rounded text-[9px] font-bold ${
                              ev.validation_status === 'SUPPORTED' ? 'bg-emerald-100 text-emerald-800' : 'bg-amber-100 text-amber-800'
                            }`}>
                              {ev.validation_status}
                            </span>
                          </div>
                          {ev.exact_quote ? (
                            <p className="italic text-slate-600 border-l-2 border-brand-400 pl-2 text-[10px]">
                              "{ev.exact_quote}"
                            </p>
                          ) : (
                            <p className="italic text-amber-700 text-[10px]">No verified direct quote or source file attached.</p>
                          )}
                          <div className="flex items-center gap-2 text-[9px] text-slate-400 font-mono">
                            <span>ID: {ev.evidence_id}</span>
                            {ev.source_version && <span>v{ev.source_version}</span>}
                            {ev.source_location && <span>Loc: {ev.source_location}</span>}
                          </div>
                        </div>
                      ))}

                      {dec.contradicting_evidence.length > 0 && (
                        <div className="space-y-1 pt-1">
                          <span className="font-bold text-rose-700 block flex items-center gap-1">
                            <AlertTriangle className="w-3 h-3 text-rose-600" />
                            Conflicting / Contradicting Evidence ({dec.contradicting_evidence.length})
                          </span>
                          {dec.contradicting_evidence.map((cev, i) => (
                            <div key={i} className="p-2.5 bg-rose-50 border border-rose-200 rounded-lg text-rose-900 text-[11px] space-y-1">
                              <span className="font-bold block">{cev.source_document_name || 'Contradicting Record'}</span>
                              <p className="italic text-[10px]">"{cev.exact_quote}"</p>
                              {cev.conflict_summary && <p className="text-[10px] text-rose-700">{cev.conflict_summary}</p>}
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Unified Chronological Event History & Audit Timeline */}
          <div className="space-y-4 pt-4 border-t border-slate-200">
            <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-2">
              <History className="w-4 h-4 text-blue-600" />
              Comparative Event Timeline & Change Provenance
            </h4>
            <p className="text-xs text-slate-500">
              Trace chronological evolution across proposals, discussions, authorized approvals, amendments, and reversals.
            </p>

            {comparisonResult.timeline.length === 0 ? (
              <p className="text-xs text-slate-400 italic py-4">No audit events recorded for the selected decisions.</p>
            ) : (
              <div className="space-y-3 relative before:absolute before:inset-0 before:left-3.5 before:w-0.5 before:bg-slate-200">
                {comparisonResult.timeline.map((event, i) => {
                  const isApproval = event.event_type === 'APPROVAL';
                  const isProposal = event.event_type === 'PROPOSAL';
                  const isReversal = event.event_type === 'REVERSAL';
                  const isSupersession = event.event_type === 'SUPERSESSION';

                  const badgeColor = isApproval
                    ? 'bg-emerald-100 text-emerald-800 border-emerald-300'
                    : isProposal
                    ? 'bg-blue-100 text-blue-800 border-blue-300'
                    : isReversal
                    ? 'bg-rose-100 text-rose-800 border-rose-300'
                    : isSupersession
                    ? 'bg-purple-100 text-purple-800 border-purple-300'
                    : 'bg-slate-100 text-slate-800 border-slate-300';

                  const dotColor = isApproval
                    ? 'bg-emerald-500'
                    : isProposal
                    ? 'bg-blue-500'
                    : isReversal
                    ? 'bg-rose-500'
                    : isSupersession
                    ? 'bg-purple-500'
                    : 'bg-slate-400';

                  return (
                    <div key={event.event_id || i} className="relative pl-8 space-y-1.5 text-xs">
                      {/* Timeline dot */}
                      <span className={`absolute left-2.5 top-2.5 -translate-x-1/2 w-3 h-3 rounded-full border-2 border-white shadow-sm ${dotColor}`} />

                      <div className="p-4 bg-slate-50 border border-slate-200 rounded-xl space-y-2 hover:bg-slate-50/80 transition-colors">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex items-center gap-2">
                            <span className={`px-2 py-0.5 rounded text-[10px] font-bold border ${badgeColor}`}>
                              {event.event_type}
                            </span>
                            <span className="font-bold text-slate-900">{event.title}</span>
                          </div>
                          <div className="flex items-center gap-3 text-[11px] font-mono text-slate-500">
                            <span>
                              Effective (Valid): <strong>{event.valid_time ? new Date(event.valid_time).toLocaleDateString() : 'Unknown Date'}</strong>
                            </span>
                            <span>•</span>
                            <span>
                              Recorded (System): <strong>{event.recorded_time ? new Date(event.recorded_time).toLocaleString() : 'Unknown Date'}</strong>
                            </span>
                          </div>
                        </div>

                        {event.description && (
                          <p className="text-slate-700 leading-relaxed">{event.description}</p>
                        )}

                        {/* Actor & Authority Verification */}
                        <div className="flex flex-wrap items-center gap-4 text-[11px] text-slate-500 pt-1 border-t border-slate-100">
                          <span>
                            Actor: <strong className="text-slate-700">{event.actor_name || event.actor_id || 'Unknown Actor'}</strong> {event.actor_role && `(${event.actor_role})`}
                          </span>
                          <span>•</span>
                          <span>
                            Authority: <strong className="text-slate-700">{event.authority_status || 'UNKNOWN_AUTHORITY'}</strong>
                          </span>
                          {event.rationale && (
                            <>
                              <span>•</span>
                              <span>
                                Rationale: <strong className="text-slate-700 italic">{event.rationale}</strong>
                              </span>
                            </>
                          )}
                        </div>

                        {/* Grounded Citation & Source */}
                        <div className="mt-2 p-2.5 bg-white border border-slate-200 rounded-lg text-[11px] space-y-1">
                          <div className="flex items-center justify-between">
                            <span className="font-semibold text-slate-800 flex items-center gap-1.5">
                              <FileText className="w-3.5 h-3.5 text-brand-600" />
                              {event.source_document_name || (event.is_missing_evidence ? 'Missing Source Document' : 'Audit Provenance Record')}
                            </span>
                            <span className={`px-1.5 py-0.2 rounded text-[9px] font-bold ${
                              event.evidence_validation_status === 'SUPPORTED' ? 'bg-emerald-100 text-emerald-800' : 'bg-amber-100 text-amber-800'
                            }`}>
                              {event.evidence_validation_status}
                            </span>
                          </div>
                          {event.exact_quote ? (
                            <p className="italic text-slate-600 border-l-2 border-brand-400 pl-2 text-[10px]">
                              "{event.exact_quote}"
                            </p>
                          ) : (
                            <p className="text-amber-700 italic text-[10px]">
                              {event.is_missing_evidence ? 'No documentary evidence recorded for this event.' : 'Exact quote not captured.'}
                            </p>
                          )}
                          <div className="flex items-center gap-3 text-[9px] text-slate-400 font-mono">
                            {event.source_document_id && <span>Doc ID: {event.source_document_id}</span>}
                            {event.source_version && <span>v{event.source_version}</span>}
                            {event.source_location && <span>Loc: {event.source_location}</span>}
                          </div>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      ) : (
        /* Standard 2-Pane: Directory Table + Detailed Slide-Over Inspector */
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          {/* Decisions List Table (7 columns) */}
          <div className="lg:col-span-7 bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden flex flex-col">
            <div className="p-3.5 border-b border-slate-200 bg-slate-50/50 flex items-center justify-between">
              <span className="text-xs font-bold text-slate-800">
                Decisions Register ({decisions.length})
              </span>
              <span className="text-[11px] text-slate-400">Select row to inspect details & timeline</span>
            </div>

            {loadingList ? (
              <div className="p-12">
                <LoadingState message="Loading decision register..." />
              </div>
            ) : decisions.length === 0 ? (
              <div className="p-8">
                <EmptyState
                  title="No Decisions Match Filters"
                  description="Try adjusting your status, authority, or search filters."
                  icon={<Scale className="w-8 h-8 text-slate-400" />}
                />
              </div>
            ) : (
              <div className="overflow-x-auto divide-y divide-slate-100 max-h-[75vh] overflow-y-auto">
                {decisions.map((d) => {
                  const isSelected = selectedDecision?.id === d.id;
                  const isChecked = selectedForCompare.includes(d.id);
                  const statusBadge = getStatusBadge(d.decision_status);

                  return (
                    <div
                      key={d.id}
                      onClick={() => loadDecisionDetail(d.id)}
                      className={`p-3.5 flex items-start gap-3 cursor-pointer transition-colors ${
                        isSelected
                          ? 'bg-brand-50/70 border-l-4 border-l-brand-600'
                          : 'hover:bg-slate-50/80 bg-white'
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={isChecked}
                        onChange={(e) => {
                          e.stopPropagation();
                          toggleCompareSelect(d.id);
                        }}
                        className="mt-1 rounded text-brand-600 focus:ring-brand-500 cursor-pointer"
                        title="Select for compare"
                      />

                      <div className="flex-1 min-w-0 space-y-1.5">
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-xs font-bold text-slate-900 truncate hover:text-brand-600">
                            {d.title}
                          </span>
                          <span
                            className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold border ${statusBadge.bg}`}
                          >
                            <span className={`w-1.5 h-1.5 rounded-full ${statusBadge.dot}`}></span>
                            {statusBadge.label}
                          </span>
                        </div>

                        <div className="flex items-center gap-3 text-[11px] text-slate-500">
                          <span>Project: <strong className="text-slate-700">{d.project_name || d.project_id || 'Global'}</strong></span>
                          <span>•</span>
                          <span>Approver: <strong className="text-slate-700">{d.approver_name || d.approver_id || 'None'}</strong></span>
                          {d.approved_amount && (
                            <>
                              <span>•</span>
                              <span className="font-semibold text-emerald-700">
                                {d.currency} {d.approved_amount.toLocaleString()}
                              </span>
                            </>
                          )}
                        </div>

                        <div className="flex items-center justify-between pt-1 text-[10px]">
                          <div className="flex items-center gap-2">
                            {getAuthorityBadge(d.authority_status)}
                            {d.has_conflicting_evidence && (
                              <span className="inline-flex items-center gap-1 text-amber-700 bg-amber-50 px-1.5 py-0.5 rounded border border-amber-200">
                                <AlertTriangle className="w-2.5 h-2.5" />
                                Conflicting
                              </span>
                            )}
                          </div>
                          <span className="text-slate-400">
                            {d.effective_date ? new Date(d.effective_date).toLocaleDateString() : 'No effective date'}
                          </span>
                        </div>
                      </div>

                      <ChevronRight className={`w-4 h-4 mt-2 ${isSelected ? 'text-brand-600' : 'text-slate-300'}`} />
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          {/* Decision Inspector Detail (5 columns) */}
          <div className="lg:col-span-5 space-y-4">
            {loadingDetail ? (
              <div className="bg-white rounded-xl border border-slate-200 p-12">
                <LoadingState message="Loading decision intelligence..." />
              </div>
            ) : selectedDecision ? (
              <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-5 space-y-5">
                {/* Header & Badges */}
                <div className="border-b border-slate-200 pb-4 space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="text-[10px] font-mono font-bold text-slate-600 bg-slate-100 px-2 py-0.5 rounded">
                      {selectedDecision.id}
                    </span>
                    <div className="flex items-center gap-1.5">
                      {getStatusBadge(selectedDecision.decision_status) && (
                        <span
                          className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold border ${
                            getStatusBadge(selectedDecision.decision_status).bg
                          }`}
                        >
                          <span className={`w-1.5 h-1.5 rounded-full ${getStatusBadge(selectedDecision.decision_status).dot}`}></span>
                          {getStatusBadge(selectedDecision.decision_status).label}
                        </span>
                      )}
                    </div>
                  </div>

                  <h2 className="text-base font-bold text-slate-900 leading-snug">
                    {selectedDecision.title}
                  </h2>

                  <p className="text-xs text-slate-600 leading-relaxed">
                    {selectedDecision.description || 'No detailed description recorded.'}
                  </p>
                </div>

                {/* Authority & Policy Check Card */}
                <div className="p-3.5 bg-slate-50 border border-slate-200 rounded-xl space-y-2 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-slate-700">Authority Verification</span>
                    {getAuthorityBadge(selectedDecision.authority_status)}
                  </div>
                  <p className="text-[11px] text-slate-600 leading-relaxed">
                    {selectedDecision.authority_explanation}
                  </p>
                  <div className="grid grid-cols-2 gap-2 pt-2 border-t border-slate-200 text-[11px]">
                    <div>
                      <span className="text-slate-400 block">Approver</span>
                      <span className="font-semibold text-slate-800">
                        {selectedDecision.approver_name || selectedDecision.approver_id || 'Unassigned / Proposal'}
                      </span>
                    </div>
                    <div>
                      <span className="text-slate-400 block">Decision Maker / Lead</span>
                      <span className="font-semibold text-slate-800">
                        {selectedDecision.decision_maker_name || selectedDecision.decision_maker_id || 'N/A'}
                      </span>
                    </div>
                  </div>
                </div>

                {/* Financial Amounts Breakdown */}
                <div className="grid grid-cols-2 gap-3 text-xs">
                  <div className="p-3 bg-blue-50/50 border border-blue-100 rounded-lg">
                    <span className="text-[11px] text-blue-600 font-medium block">Proposed Amount</span>
                    <span className="text-sm font-bold text-blue-900 mt-0.5 block">
                      {selectedDecision.proposed_amount
                        ? `${selectedDecision.currency} ${selectedDecision.proposed_amount.toLocaleString()}`
                        : 'None stated'}
                    </span>
                  </div>

                  <div className="p-3 bg-emerald-50/50 border border-emerald-100 rounded-lg">
                    <span className="text-[11px] text-emerald-600 font-medium block">Approved Amount</span>
                    <span className="text-sm font-bold text-emerald-900 mt-0.5 block">
                      {selectedDecision.approved_amount
                        ? `${selectedDecision.currency} ${selectedDecision.approved_amount.toLocaleString()}`
                        : 'Not approved'}
                    </span>
                  </div>
                </div>

                {/* Conditions (if any) */}
                {selectedDecision.decision_conditions && selectedDecision.decision_conditions.length > 0 && (
                  <div className="p-3 bg-amber-50/60 border border-amber-200 rounded-lg text-xs space-y-1">
                    <span className="font-bold text-amber-900 block flex items-center gap-1.5">
                      <AlertTriangle className="w-3.5 h-3.5 text-amber-600" />
                      Conditions for Approval:
                    </span>
                    <ul className="list-disc list-inside text-[11px] text-amber-800 space-y-0.5">
                      {selectedDecision.decision_conditions.map((cond, idx) => (
                        <li key={idx}>{cond}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {/* Action Buttons: Lifecycle Transition & Human Review */}
                <div className="flex items-center gap-2 pt-2 border-t border-slate-200">
                  <button
                    onClick={() => {
                      setTransitionTargetStatus('APPROVED');
                      setTransitionReason('');
                      setShowTransitionModal(true);
                    }}
                    className="flex-1 py-1.5 px-3 bg-brand-600 hover:bg-brand-700 text-white text-xs font-semibold rounded-lg shadow-sm transition-colors flex items-center justify-center gap-1.5"
                  >
                    <ArrowRight className="w-3.5 h-3.5" />
                    Transition Status
                  </button>

                  <button
                    onClick={() => {
                      setReviewReason('');
                      setReviewNotes('');
                      setShowReviewModal(true);
                    }}
                    className="py-1.5 px-3 bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-semibold rounded-lg transition-colors flex items-center justify-center gap-1.5"
                  >
                    <FileCheck className="w-3.5 h-3.5" />
                    Review
                  </button>
                </div>

                {/* Evidence Panel */}
                <div className="space-y-3 pt-3 border-t border-slate-200">
                  <div className="flex items-center justify-between">
                    <h3 className="text-xs font-bold text-slate-800 uppercase tracking-wider flex items-center gap-1.5">
                      <FileText className="w-3.5 h-3.5 text-blue-600" />
                      Traceable Evidence ({selectedDecision.supporting_evidence.length + selectedDecision.contradicting_evidence.length})
                    </h3>
                  </div>

                  {selectedDecision.supporting_evidence.length === 0 &&
                  selectedDecision.contradicting_evidence.length === 0 ? (
                    <div className="p-3 bg-slate-50 border border-slate-200 rounded-lg text-xs text-slate-500">
                      No explicit citation excerpts linked to this decision record.
                    </div>
                  ) : (
                    <div className="space-y-2.5 max-h-60 overflow-y-auto pr-1">
                      {selectedDecision.supporting_evidence.map((ev, i) => (
                        <div key={i} className="p-3 bg-slate-50 border border-slate-200 rounded-lg text-xs space-y-1.5">
                          <div className="flex items-center justify-between">
                            {getEvidenceTypeBadge(ev.evidence_classification)}
                            <span className="text-[10px] text-slate-400">
                              {ev.evidence_timestamp ? new Date(ev.evidence_timestamp).toLocaleDateString() : 'Recent'}
                            </span>
                          </div>
                          <blockquote className="italic text-slate-700 border-l-2 border-brand-500 pl-2 text-[11px] leading-relaxed">
                            "{ev.exact_quote}"
                          </blockquote>
                          <div className="text-[10px] text-slate-400 flex items-center justify-between">
                            <span>Doc: {ev.source_document_name || ev.source_document_id.slice(0, 8)}</span>
                            {ev.page_number && <span>Page {ev.page_number}</span>}
                          </div>
                        </div>
                      ))}

                      {selectedDecision.contradicting_evidence.map((ev, i) => (
                        <div key={`c-${i}`} className="p-3 bg-rose-50/50 border border-rose-200 rounded-lg text-xs space-y-1.5">
                          <div className="flex items-center justify-between">
                            {getEvidenceTypeBadge(ev.evidence_classification)}
                            <span className="text-[10px] text-rose-500">Contradiction</span>
                          </div>
                          <blockquote className="italic text-rose-900 border-l-2 border-rose-500 pl-2 text-[11px] leading-relaxed">
                            "{ev.exact_quote}"
                          </blockquote>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Audit Trail Timeline */}
                <div className="space-y-3 pt-3 border-t border-slate-200">
                  <h3 className="text-xs font-bold text-slate-800 uppercase tracking-wider flex items-center gap-1.5">
                    <History className="w-3.5 h-3.5 text-purple-600" />
                    Immutable Audit Trail
                  </h3>

                  {selectedDecision.history.length === 0 ? (
                    <div className="p-3 bg-slate-50 border border-slate-200 rounded-lg text-xs text-slate-500">
                      Initial creation record only.
                    </div>
                  ) : (
                    <div className="relative pl-5 space-y-3 before:absolute before:left-2 before:top-2 before:bottom-2 before:w-0.5 before:bg-slate-200">
                      {selectedDecision.history.map((h, idx) => (
                        <div key={idx} className="relative text-xs">
                          <div className="absolute -left-5 top-1 w-2.5 h-2.5 rounded-full bg-brand-600 ring-4 ring-white" />
                          <div className="p-2.5 bg-slate-50 rounded-lg border border-slate-200 space-y-1">
                            <div className="flex items-center justify-between">
                              <span className="font-semibold text-slate-800">
                                {h.previous_status ? `${h.previous_status} → ${h.new_status}` : h.new_status}
                              </span>
                              <span className="text-[10px] text-slate-400">
                                {new Date(h.created_at).toLocaleDateString()}
                              </span>
                            </div>
                            <p className="text-[11px] text-slate-600">{h.transition_reason}</p>
                            <div className="text-[10px] text-slate-400">
                              Actor: <span className="font-medium text-slate-700">{h.actor_id || 'System'}</span>
                            </div>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ) : (
              <div className="bg-white rounded-xl border border-slate-200 p-12">
                <EmptyState
                  title="No Decision Selected"
                  description="Click on any decision from the register to inspect its authority validation, amounts, evidence citations, and lifecycle timeline."
                />
              </div>
            )}
          </div>
        </div>
      )}

      {/* Transition Status Modal */}
      {showTransitionModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-lg w-full p-6 shadow-2xl space-y-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <h3 className="text-base font-bold text-slate-900">Transition Decision Lifecycle</h3>
              <button
                onClick={() => setShowTransitionModal(false)}
                className="text-slate-400 hover:text-slate-600"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleTransitionSubmit} className="space-y-4 text-xs">
              <div>
                <label className="block font-medium text-slate-700 mb-1">Target Lifecycle Status</label>
                <select
                  value={transitionTargetStatus}
                  onChange={(e) => setTransitionTargetStatus(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-brand-500 font-semibold"
                >
                  <option value="UNDER_REVIEW">UNDER_REVIEW</option>
                  <option value="APPROVED">APPROVED</option>
                  <option value="CONDITIONALLY_APPROVED">CONDITIONALLY_APPROVED</option>
                  <option value="REJECTED">REJECTED</option>
                  <option value="IMPLEMENTED">IMPLEMENTED</option>
                  <option value="REVOKED">REVOKED</option>
                  <option value="SUPERSEDED">SUPERSEDED</option>
                </select>
              </div>

              <div>
                <label className="block font-medium text-slate-700 mb-1">Actor ID / Approver</label>
                <input
                  type="text"
                  required
                  value={transitionActor}
                  onChange={(e) => setTransitionActor(e.target.value)}
                  placeholder="e.g. dept_head_01, cto_01, director_01"
                  className="w-full px-3 py-2 rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-brand-500"
                />
              </div>

              <div>
                <label className="block font-medium text-slate-700 mb-1">
                  Approved Amount (Optional financial authorization)
                </label>
                <input
                  type="number"
                  value={transitionAmount}
                  onChange={(e) => setTransitionAmount(e.target.value)}
                  placeholder="e.g. 4000000"
                  className="w-full px-3 py-2 rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-brand-500"
                />
              </div>

              <div>
                <label className="block font-medium text-slate-700 mb-1">
                  Conditions for Approval (One per line, optional)
                </label>
                <textarea
                  rows={2}
                  value={transitionConditions}
                  onChange={(e) => setTransitionConditions(e.target.value)}
                  placeholder="e.g. Subject to quarterly security audit\nPhased deployment over 6 months"
                  className="w-full px-3 py-2 rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-brand-500"
                />
              </div>

              <div>
                <label className="block font-medium text-slate-700 mb-1">Transition Reason / Rationale</label>
                <textarea
                  required
                  rows={3}
                  value={transitionReason}
                  onChange={(e) => setTransitionReason(e.target.value)}
                  placeholder="Explain why this transition is occurring with reference to authorized meetings or memos..."
                  className="w-full px-3 py-2 rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-brand-500"
                />
              </div>

              <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-100">
                <button
                  type="button"
                  onClick={() => setShowTransitionModal(false)}
                  className="px-4 py-2 rounded-lg border border-slate-200 hover:bg-slate-50 text-slate-600 font-medium"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={actionLoading}
                  className="px-4 py-2 rounded-lg bg-brand-600 hover:bg-brand-700 text-white font-semibold disabled:opacity-50"
                >
                  {actionLoading ? 'Recording...' : 'Commit Lifecycle Transition'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Human Review Modal */}
      {showReviewModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-lg w-full p-6 shadow-2xl space-y-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <h3 className="text-base font-bold text-slate-900">Resolve Decision Authority Review</h3>
              <button
                onClick={() => setShowReviewModal(false)}
                className="text-slate-400 hover:text-slate-600"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleReviewSubmit} className="space-y-4 text-xs">
              <div>
                <label className="block font-medium text-slate-700 mb-1">Review Action</label>
                <select
                  value={reviewAction}
                  onChange={(e) => setReviewAction(e.target.value as any)}
                  className="w-full px-3 py-2 rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-brand-500 font-semibold"
                >
                  <option value="CONFIRM">CONFIRM (Verify authority and keep approval)</option>
                  <option value="REJECT">REJECT (Reject unauthorized claim)</option>
                  <option value="MARK_UNKNOWN">MARK_UNKNOWN (Insufficient authority evidence)</option>
                  <option value="RESOLVE_CONFLICT">RESOLVE_CONFLICT (Resolve conflicting evidence)</option>
                </select>
              </div>

              <div>
                <label className="block font-medium text-slate-700 mb-1">Reviewer ID</label>
                <input
                  type="text"
                  required
                  value={reviewerId}
                  onChange={(e) => setReviewerId(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-brand-500"
                />
              </div>

              <div>
                <label className="block font-medium text-slate-700 mb-1">Resolution Reason</label>
                <input
                  type="text"
                  required
                  value={reviewReason}
                  onChange={(e) => setReviewReason(e.target.value)}
                  placeholder="e.g. Reviewed executive committee minutes confirming authorization"
                  className="w-full px-3 py-2 rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-brand-500"
                />
              </div>

              <div>
                <label className="block font-medium text-slate-700 mb-1">Resolution Notes (Optional)</label>
                <textarea
                  rows={3}
                  value={reviewNotes}
                  onChange={(e) => setReviewNotes(e.target.value)}
                  placeholder="Additional context or policy overrides applied..."
                  className="w-full px-3 py-2 rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-brand-500"
                />
              </div>

              <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-100">
                <button
                  type="button"
                  onClick={() => setShowReviewModal(false)}
                  className="px-4 py-2 rounded-lg border border-slate-200 hover:bg-slate-50 text-slate-600 font-medium"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={actionLoading}
                  className="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-semibold disabled:opacity-50"
                >
                  {actionLoading ? 'Saving...' : 'Resolve Review'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
