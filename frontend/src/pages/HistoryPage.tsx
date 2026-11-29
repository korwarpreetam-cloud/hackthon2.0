import React, { useState, useEffect } from 'react';
import { api } from '../services/api';
import {
  TemporalFactDTO,
  BitemporalQueryResponse,
  HistoricalComparisonResponse,
  EntityHistoricalStateDTO,
  TimelineEventDTO,
  HistoricalAnswerDTO,
  TemporalValidationReportDTO,
} from '../types';
import { LoadingState } from '../components/common/LoadingState';
import {
  Clock,
  Calendar,
  History,
  GitCompare,
  HelpCircle,
  ShieldCheck,
  AlertTriangle,
  RotateCcw,
  FileText,
  Search,
  Sparkles,
  ArrowRight,
  CheckCircle2,
  XCircle,
  Layers,
  ArrowUpRight,
  AlertCircle,
} from 'lucide-react';

export const HistoryPage: React.FC = () => {
  const [activeTab, setActiveTab] = useState<'explorer' | 'timeline' | 'comparison' | 'ask'>('explorer');

  // Explorer State
  const [selectedEntityId, setSelectedEntityId] = useState<string>('prj-cloud-mig');
  const [validDate, setValidDate] = useState<string>('2026-01-03');
  const [knownDate, setKnownDate] = useState<string>('2026-01-05');
  const [entityState, setEntityState] = useState<EntityHistoricalStateDTO | null>(null);
  const [loadingState, setLoadingState] = useState<boolean>(false);
  const [errorState, setErrorState] = useState<string | null>(null);

  // Timeline State
  const [timelineEvents, setTimelineEvents] = useState<TimelineEventDTO[]>([]);
  const [loadingTimeline, setLoadingTimeline] = useState<boolean>(false);

  // Comparison State
  const [compareDateA, setCompareDateA] = useState<string>('2026-01-03');
  const [compareDateB, setCompareDateB] = useState<string>('2026-01-16');
  const [compareMode, setCompareMode] = useState<'VALID_TIME' | 'TRANSACTION_TIME'>('VALID_TIME');
  const [comparisonResult, setComparisonResult] = useState<HistoricalComparisonResponse | null>(null);
  const [loadingComparison, setLoadingComparison] = useState<boolean>(false);

  // Q&A State
  const [queryText, setQueryText] = useState<string>('What was approved on 3 January?');
  const [qaAnswer, setQaAnswer] = useState<HistoricalAnswerDTO | null>(null);
  const [loadingQa, setLoadingQa] = useState<boolean>(false);

  // Seeding & Feedback State
  const [seedStatus, setSeedStatus] = useState<string | null>(null);
  const [validationReport, setValidationReport] = useState<TemporalValidationReportDTO | null>(null);

  // Dynamic projects list
  const [projectsList, setProjectsList] = useState<{ id: string; project_code: string; name: string }[]>([]);

  useEffect(() => {
    api.getProjects()
      .then((res) => {
        const items = res.items || [];
        setProjectsList(items);
        const hasCloud = items.some((p: any) => p.project_code === 'PRJ-CLOUD' || p.id === 'prj-cloud-mig');
        if (!hasCloud && items.length > 0 && selectedEntityId === 'prj-cloud-mig') {
          // Keep prj-cloud-mig as default demo, but projects are available
        }
      })
      .catch((err) => console.error('Failed to load projects for history:', err));
  }, []);

  // Load initial explorer data
  useEffect(() => {
    loadEntityState();
  }, [selectedEntityId, validDate, knownDate]);

  useEffect(() => {
    if (activeTab === 'timeline') {
      loadTimeline();
    } else if (activeTab === 'comparison') {
      runComparison();
    }
  }, [activeTab, selectedEntityId]);

  const loadEntityState = async () => {
    setLoadingState(true);
    setErrorState(null);
    try {
      const vIso = validDate ? `${validDate}T12:00:00Z` : undefined;
      const kIso = knownDate ? `${knownDate}T12:00:00Z` : undefined;
      const res = await api.getEntityHistoricalState(selectedEntityId, vIso, kIso);
      setEntityState(res);
    } catch (err: any) {
      setErrorState(err.message || 'Failed to load historical entity state');
    } finally {
      setLoadingState(false);
    }
  };

  const loadTimeline = async () => {
    setLoadingTimeline(true);
    try {
      const res = await api.getEntityTimeline(selectedEntityId);
      setTimelineEvents(res);
    } catch (err: any) {
      console.error(err);
    } finally {
      setLoadingTimeline(false);
    }
  };

  const runComparison = async () => {
    setLoadingComparison(true);
    try {
      const dateA = `${compareDateA}T12:00:00Z`;
      const dateB = `${compareDateB}T12:00:00Z`;
      const res = await api.compareHistoricalDates(dateA, dateB, compareMode, undefined, selectedEntityId);
      setComparisonResult(res);
    } catch (err: any) {
      console.error(err);
    } finally {
      setLoadingComparison(false);
    }
  };

  const handleAskQuestion = async (textToAsk?: string) => {
    const q = textToAsk || queryText;
    if (!q.trim()) return;
    setLoadingQa(true);
    try {
      const res = await api.askHistoricalQuestion(q, selectedEntityId);
      setQaAnswer(res);
    } catch (err: any) {
      console.error(err);
    } finally {
      setLoadingQa(false);
    }
  };

  const handleSeedDemo = async () => {
    setSeedStatus('Seeding 5-step demonstration scenario (Jan 1 -> Jan 20)...');
    try {
      const res = await api.seedDemoHistory();
      setSeedStatus(`Success! Seeded ${res.facts_seeded} facts for ${res.project_id}.`);
      loadEntityState();
      loadTimeline();
      // Run comparison
      runComparison();
      // Also ask first demo question
      handleAskQuestion('What was approved on 3 January?');
    } catch (err: any) {
      setSeedStatus(`Error seeding demo: ${err.message}`);
    }
  };

  return (
    <div className="space-y-6 max-w-7xl mx-auto pb-16">
      {/* Page Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 bg-white p-6 rounded-2xl border border-slate-200/80 shadow-sm">
        <div>
          <div className="flex items-center gap-2.5">
            <div className="p-2 bg-indigo-50 text-indigo-600 rounded-lg">
              <Clock className="w-5 h-5" />
            </div>
            <div>
              <h1 className="text-xl font-bold text-slate-900 tracking-tight">
                Historical Correctness & Temporal Intelligence
              </h1>
              <p className="text-xs text-slate-500 mt-0.5">
                Bitemporal state reconstruction, point-in-time auditing, and retroactive truth preservation.
              </p>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <button
            onClick={handleSeedDemo}
            className="px-3.5 py-2 text-xs font-semibold text-indigo-700 bg-indigo-50 hover:bg-indigo-100 border border-indigo-200 rounded-lg transition-all flex items-center gap-1.5 shadow-xs"
          >
            <Sparkles className="w-3.5 h-3.5 text-indigo-600" />
            Seed Demo Scenario (Jan 1–20)
          </button>
        </div>
      </div>

      {seedStatus && (
        <div className="p-3 bg-indigo-50/80 border border-indigo-200 text-indigo-800 text-xs rounded-xl flex items-center justify-between">
          <span>{seedStatus}</span>
          <button onClick={() => setSeedStatus(null)} className="text-indigo-600 hover:text-indigo-900 font-bold ml-4">
            ✕
          </button>
        </div>
      )}

      {/* Tabs */}
      <div className="flex items-center gap-2 border-b border-slate-200">
        <button
          onClick={() => setActiveTab('explorer')}
          className={`pb-3 px-4 text-xs font-semibold flex items-center gap-2 border-b-2 transition-all ${
            activeTab === 'explorer'
              ? 'border-indigo-600 text-indigo-600'
              : 'border-transparent text-slate-500 hover:text-slate-800'
          }`}
        >
          <History className="w-4 h-4" />
          Bitemporal Explorer & State Reconstruction
        </button>

        <button
          onClick={() => {
            setActiveTab('timeline');
            loadTimeline();
          }}
          className={`pb-3 px-4 text-xs font-semibold flex items-center gap-2 border-b-2 transition-all ${
            activeTab === 'timeline'
              ? 'border-indigo-600 text-indigo-600'
              : 'border-transparent text-slate-500 hover:text-slate-800'
          }`}
        >
          <Layers className="w-4 h-4" />
          Chronological Timeline
        </button>

        <button
          onClick={() => {
            setActiveTab('comparison');
            runComparison();
          }}
          className={`pb-3 px-4 text-xs font-semibold flex items-center gap-2 border-b-2 transition-all ${
            activeTab === 'comparison'
              ? 'border-indigo-600 text-indigo-600'
              : 'border-transparent text-slate-500 hover:text-slate-800'
          }`}
        >
          <GitCompare className="w-4 h-4" />
          Historical State Diff (Date A vs B)
        </button>

        <button
          onClick={() => setActiveTab('ask')}
          className={`pb-3 px-4 text-xs font-semibold flex items-center gap-2 border-b-2 transition-all ${
            activeTab === 'ask'
              ? 'border-indigo-600 text-indigo-600'
              : 'border-transparent text-slate-500 hover:text-slate-800'
          }`}
        >
          <HelpCircle className="w-4 h-4" />
          Natural-Language Historical Q&A
        </button>
      </div>

      {/* TAB 1: BITEMPORAL EXPLORER */}
      {activeTab === 'explorer' && (
        <div className="space-y-6">
          {/* Filter Bar */}
          <div className="bg-white p-5 rounded-xl border border-slate-200/80 shadow-xs grid grid-cols-1 md:grid-cols-3 gap-4 items-end">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                Target Entity / Project
              </label>
              <select
                value={selectedEntityId}
                onChange={(e) => setSelectedEntityId(e.target.value)}
                className="w-full text-xs bg-slate-50 border border-slate-300 rounded-lg px-3 py-2 text-slate-900 focus:ring-2 focus:ring-indigo-500 font-medium"
              >
                <option value="prj-cloud-mig">PRJ-CLOUD — Cloud Migration 2026 (Demo Dataset)</option>
                {projectsList
                  .filter((p) => p.project_code !== 'PRJ-CLOUD' && p.id !== 'prj-cloud-mig')
                  .map((p) => (
                    <option key={p.id} value={p.project_code}>
                      {p.project_code} — {p.name}
                    </option>
                  ))}
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1.5 flex items-center gap-1.5">
                <Calendar className="w-3.5 h-3.5 text-indigo-600" />
                Valid-Time Date (When True in Reality)
              </label>
              <input
                type="date"
                value={validDate}
                onChange={(e) => setValidDate(e.target.value)}
                className="w-full text-xs bg-slate-50 border border-slate-300 rounded-lg px-3 py-2 text-slate-900 focus:ring-2 focus:ring-indigo-500"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1.5 flex items-center gap-1.5">
                <Clock className="w-3.5 h-3.5 text-purple-600" />
                Transaction-Time Date (When Known by System)
              </label>
              <input
                type="date"
                value={knownDate}
                onChange={(e) => setKnownDate(e.target.value)}
                className="w-full text-xs bg-slate-50 border border-slate-300 rounded-lg px-3 py-2 text-slate-900 focus:ring-2 focus:ring-indigo-500"
              />
            </div>
          </div>

          {loadingState && <LoadingState message="Reconstructing historical bitemporal slice..." />}

          {errorState && (
            <div className="p-4 bg-rose-50 border border-rose-200 text-rose-800 text-xs rounded-xl">
              {errorState}
            </div>
          )}

          {!loadingState && entityState && (
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              {/* Left Column: Reconstructed Entity Attributes */}
              <div className="lg:col-span-1 bg-white p-6 rounded-2xl border border-slate-200/80 shadow-xs space-y-4">
                <div className="border-b border-slate-100 pb-3">
                  <span className="text-[10px] font-bold uppercase tracking-wider text-indigo-600 bg-indigo-50 px-2 py-0.5 rounded">
                    {entityState.subject_type}
                  </span>
                  <h3 className="text-base font-bold text-slate-900 mt-1">
                    {entityState.canonical_name}
                  </h3>
                  <p className="text-xs text-slate-500">ID: {entityState.subject_entity_id}</p>
                </div>

                <div>
                  <h4 className="text-xs font-semibold text-slate-700 uppercase tracking-wider mb-2">
                    Reconstructed State as of Coordinates
                  </h4>
                  <div className="space-y-1 text-xs text-slate-600 bg-slate-50 p-3 rounded-lg border border-slate-100">
                    <div><strong>Valid Time:</strong> {validDate || 'Latest'}</div>
                    <div><strong>Transaction Time:</strong> {knownDate || 'Latest'}</div>
                  </div>
                </div>

                <div>
                  <h4 className="text-xs font-semibold text-slate-700 uppercase tracking-wider mb-2">
                    Active Attributes
                  </h4>
                  {Object.keys(entityState.reconstructed_attributes).length === 0 ? (
                    <div className="p-4 text-xs text-slate-400 bg-slate-50 rounded-lg text-center">
                      No active facts known at this temporal coordinate.
                    </div>
                  ) : (
                    <div className="space-y-2">
                      {Object.entries(entityState.reconstructed_attributes).map(([key, value]) => (
                        <div key={key} className="flex justify-between items-center text-xs p-2 bg-slate-50 rounded-lg border border-slate-100">
                          <span className="font-medium text-slate-600">{key.replace('_', ' ')}</span>
                          <span className="font-bold text-slate-900">
                            {typeof value === 'number' ? `₹${(value / 100000).toFixed(1)}L` : String(value)}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {entityState.known_conflicts.length > 0 && (
                  <div className="p-3 bg-amber-50 border border-amber-200 text-amber-800 text-xs rounded-xl">
                    <div className="font-semibold flex items-center gap-1 mb-1">
                      <AlertTriangle className="w-3.5 h-3.5" />
                      Known Conflicts:
                    </div>
                    {entityState.known_conflicts.map((c, i) => (
                      <div key={i}>• {c}</div>
                    ))}
                  </div>
                )}
              </div>

              {/* Right Column: Bitemporal Facts Table & Evidence */}
              <div className="lg:col-span-2 space-y-6">
                <div className="bg-white p-6 rounded-2xl border border-slate-200/80 shadow-xs">
                  <div className="flex items-center justify-between mb-4">
                    <h3 className="text-sm font-bold text-slate-900">
                      Bitemporal Facts Active at Query Slice ({entityState.active_facts.length})
                    </h3>
                    <span className="text-xs text-slate-500">Half-open intervals [from, to)</span>
                  </div>

                  {entityState.active_facts.length === 0 ? (
                    <div className="text-center py-10 px-4 bg-slate-50/70 rounded-xl border border-slate-100 space-y-3">
                      <AlertCircle className="w-8 h-8 text-slate-400 mx-auto" />
                      <div className="text-xs font-semibold text-slate-800">
                        0 Bitemporal Facts Active at this Point in Time
                      </div>
                      <p className="text-xs text-slate-500 max-w-md mx-auto leading-relaxed">
                        No historical facts match Valid Time: <strong>{validDate || 'Latest'}</strong> and Transaction Time: <strong>{knownDate || 'Latest'}</strong> for <strong>{entityState.canonical_name}</strong>.
                      </p>
                      <div className="flex flex-wrap items-center justify-center gap-2 pt-2">
                        <button
                          onClick={() => {
                            setSelectedEntityId('prj-cloud-mig');
                            setValidDate('2026-01-03');
                            setKnownDate('2026-01-05');
                          }}
                          className="px-3 py-1.5 bg-indigo-50 text-indigo-700 hover:bg-indigo-100 rounded-lg text-xs font-semibold transition-colors"
                        >
                          Load Cloud Migration Demo (Jan 3, 2026)
                        </button>
                        <button
                          onClick={handleSeedDemo}
                          className="px-3 py-1.5 bg-indigo-600 text-white hover:bg-indigo-700 rounded-lg text-xs font-semibold shadow-xs transition-colors flex items-center gap-1"
                        >
                          <Sparkles className="w-3.5 h-3.5" />
                          Seed Demo Scenario
                        </button>
                      </div>
                    </div>
                  ) : (
                    <div className="overflow-x-auto">
                      <table className="w-full text-left text-xs">
                        <thead>
                          <tr className="border-b border-slate-100 text-slate-500 font-semibold">
                            <th className="pb-2">Predicate</th>
                            <th className="pb-2">Value</th>
                            <th className="pb-2">Valid From – To</th>
                            <th className="pb-2">Recorded At</th>
                            <th className="pb-2">Status</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100">
                          {entityState.active_facts.map((f) => (
                            <tr key={f.id} className="hover:bg-slate-50/50">
                              <td className="py-2.5 font-medium text-slate-900">{f.predicate}</td>
                              <td className="py-2.5 font-bold text-slate-800">
                                {f.numeric_value ? `₹${(f.numeric_value / 100000).toFixed(1)}L` : f.object_value}
                              </td>
                              <td className="py-2.5 text-slate-600">
                                {new Date(f.valid_from).toLocaleDateString()} →{' '}
                                {f.valid_to ? new Date(f.valid_to).toLocaleDateString() : 'Active'}
                              </td>
                              <td className="py-2.5 text-purple-700">
                                {new Date(f.recorded_at).toLocaleDateString()}
                              </td>
                              <td className="py-2.5">
                                <span
                                  className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                                    f.status === 'TEMPORALLY_VALID'
                                      ? 'bg-emerald-50 text-emerald-700'
                                      : f.status === 'REVOKED'
                                      ? 'bg-rose-50 text-rose-700'
                                      : 'bg-amber-50 text-amber-700'
                                  }`}
                                >
                                  {f.status}
                                </span>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>

                {/* Evidence Citations Panel */}
                <div className="bg-white p-6 rounded-2xl border border-slate-200/80 shadow-xs">
                  <h3 className="text-sm font-bold text-slate-900 mb-3 flex items-center gap-2">
                    <FileText className="w-4 h-4 text-indigo-600" />
                    Verified Evidence Provenance ({entityState.evidence_citations.length})
                  </h3>
                  {entityState.evidence_citations.length === 0 ? (
                    <div className="text-xs text-slate-400 py-4 px-3 bg-slate-50/50 rounded-xl border border-slate-100 text-center">
                      No direct citations linked to this specific temporal slice. As new facts and revisions are ingested, provenance citations will appear here.
                    </div>
                  ) : (
                    <div className="space-y-2">
                      {entityState.evidence_citations.map((c, i) => (
                        <div key={i} className="p-3 bg-slate-50 rounded-xl border border-slate-100 text-xs flex justify-between items-center">
                          <div>
                            <span className="font-semibold text-slate-800">{c.predicate}: </span>
                            <span className="text-slate-600 font-mono text-[11px]">
                              {c.value} (Doc: {c.source_document_id || 'N/A'})
                            </span>
                          </div>
                          <span className="px-2 py-0.5 bg-emerald-50 text-emerald-700 font-bold rounded text-[10px]">
                            {c.verification_status || 'VERIFIED'}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* TAB 2: CHRONOLOGICAL TIMELINE */}
      {activeTab === 'timeline' && (
        <div className="bg-white p-6 rounded-2xl border border-slate-200/80 shadow-xs space-y-6">
          <div className="flex flex-wrap items-center justify-between border-b border-slate-100 pb-4 gap-4">
            <div>
              <h2 className="text-sm font-bold text-slate-900">Chronological Event Timeline</h2>
              <p className="text-xs text-slate-500">
                Independent tracking of Event Time (Reality) vs Recording Time (System Ingestion).
              </p>
            </div>
            <div className="flex items-center gap-3">
              <select
                value={selectedEntityId}
                onChange={(e) => setSelectedEntityId(e.target.value)}
                className="text-xs bg-slate-50 border border-slate-300 rounded-lg px-2.5 py-1.5 text-slate-800 font-medium"
              >
                <option value="prj-cloud-mig">PRJ-CLOUD (Demo)</option>
                {projectsList
                  .filter((p) => p.project_code !== 'PRJ-CLOUD' && p.id !== 'prj-cloud-mig')
                  .map((p) => (
                    <option key={p.id} value={p.project_code}>
                      {p.project_code} — {p.name}
                    </option>
                  ))}
              </select>
              <button
                onClick={loadTimeline}
                className="text-xs text-indigo-600 hover:text-indigo-800 font-semibold flex items-center gap-1"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                Refresh
              </button>
            </div>
          </div>

          {loadingTimeline && <LoadingState message="Loading timeline..." />}

          {!loadingTimeline && timelineEvents.length === 0 ? (
            <div className="text-center py-12 text-xs text-slate-400">
              No timeline events recorded yet. Click "Seed Demo Scenario" above to populate sample events.
            </div>
          ) : (
            <div className="relative pl-6 space-y-6 before:absolute before:left-2.5 before:top-2 before:bottom-2 before:w-0.5 before:bg-slate-200">
              {timelineEvents.map((evt) => (
                <div key={evt.id} className="relative group">
                  <div className="absolute -left-6 top-1 w-3.5 h-3.5 rounded-full border-2 border-white bg-indigo-600 shadow-xs" />
                  <div className="bg-slate-50 hover:bg-slate-100/70 transition-all p-4 rounded-xl border border-slate-200/80 space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="px-2 py-0.5 bg-indigo-100 text-indigo-800 text-[10px] font-bold rounded">
                          {evt.event_type}
                        </span>
                        <h4 className="text-xs font-bold text-slate-900">{evt.title}</h4>
                      </div>
                      <div className="flex items-center gap-3 text-[11px]">
                        <span className="text-slate-600 font-medium flex items-center gap-1">
                          <Calendar className="w-3 h-3 text-indigo-600" />
                          Event: {new Date(evt.event_timestamp).toLocaleDateString()}
                        </span>
                        <span className="text-purple-700 font-medium flex items-center gap-1">
                          <Clock className="w-3 h-3 text-purple-600" />
                          Recorded: {new Date(evt.recorded_timestamp).toLocaleDateString()}
                        </span>
                      </div>
                    </div>

                    <p className="text-xs text-slate-600">{evt.description}</p>

                    <div className="flex items-center gap-4 text-[11px] text-slate-500 pt-1">
                      {evt.source_document_id && <span>Source: {evt.source_document_id}</span>}
                      {evt.is_retroactive && (
                        <span className="px-2 py-0.5 bg-amber-50 text-amber-700 rounded font-semibold text-[10px]">
                          Retroactive
                        </span>
                      )}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* TAB 3: HISTORICAL COMPARISON */}
      {activeTab === 'comparison' && (
        <div className="bg-white p-6 rounded-2xl border border-slate-200/80 shadow-xs space-y-6">
          <div>
            <h2 className="text-sm font-bold text-slate-900">Historical Comparison Engine</h2>
            <p className="text-xs text-slate-500">
              Calculate exact attribute diffs between two historical dates.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-4 gap-4 items-end bg-slate-50 p-4 rounded-xl border border-slate-200">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Date A (Start)</label>
              <input
                type="date"
                value={compareDateA}
                onChange={(e) => setCompareDateA(e.target.value)}
                className="w-full text-xs bg-white border border-slate-300 rounded-lg px-3 py-2 text-slate-900"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Date B (End)</label>
              <input
                type="date"
                value={compareDateB}
                onChange={(e) => setCompareDateB(e.target.value)}
                className="w-full text-xs bg-white border border-slate-300 rounded-lg px-3 py-2 text-slate-900"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Mode</label>
              <select
                value={compareMode}
                onChange={(e: any) => setCompareMode(e.target.value)}
                className="w-full text-xs bg-white border border-slate-300 rounded-lg px-3 py-2 text-slate-900"
              >
                <option value="VALID_TIME">Valid Time (Real-World Evolution)</option>
                <option value="TRANSACTION_TIME">Transaction Time (System Learning)</option>
              </select>
            </div>

            <button
              onClick={runComparison}
              disabled={loadingComparison}
              className="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white font-semibold text-xs rounded-lg transition-all"
            >
              Compare Dates
            </button>
          </div>

          {loadingComparison && <LoadingState message="Computing state diff between historical dates..." />}

          {!loadingComparison && comparisonResult && (
            <div className="space-y-4">
              <div className="p-3 bg-indigo-50/80 border border-indigo-200 text-indigo-900 text-xs rounded-xl font-medium">
                {comparisonResult.summary}
              </div>

              {comparisonResult.changes.length === 0 ? (
                <div className="p-8 text-center text-xs text-slate-400">
                  No state changes detected between {compareDateA} and {compareDateB}.
                </div>
              ) : (
                <div className="space-y-3">
                  {comparisonResult.changes.map((item, idx) => (
                    <div
                      key={idx}
                      className="p-4 rounded-xl border border-slate-200/80 bg-white flex flex-col md:flex-row md:items-center justify-between gap-3 shadow-xs"
                    >
                      <div className="space-y-1">
                        <div className="flex items-center gap-2">
                          <span
                            className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                              item.diff_type === 'ADDED'
                                ? 'bg-emerald-50 text-emerald-700'
                                : item.diff_type === 'REMOVED'
                                ? 'bg-rose-50 text-rose-700'
                                : 'bg-amber-50 text-amber-700'
                            }`}
                          >
                            {item.diff_type}
                          </span>
                          <span className="font-bold text-xs text-slate-900">{item.predicate}</span>
                        </div>
                        <p className="text-xs text-slate-600">{item.change_reason}</p>
                      </div>

                      <div className="flex items-center gap-3 text-xs bg-slate-50 px-3 py-2 rounded-lg border border-slate-100 font-mono">
                        <span className="text-slate-500">{item.previous_value || 'None'}</span>
                        <ArrowRight className="w-3.5 h-3.5 text-slate-400" />
                        <span className="font-bold text-slate-900">{item.new_value || 'Revoked / None'}</span>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* TAB 4: NATURAL LANGUAGE HISTORICAL Q&A */}
      {activeTab === 'ask' && (
        <div className="bg-white p-6 rounded-2xl border border-slate-200/80 shadow-xs space-y-6">
          <div>
            <h2 className="text-sm font-bold text-slate-900">Historical Intelligence Q&A</h2>
            <p className="text-xs text-slate-500">
              Query historical organizational memory using natural language with verifiable date interpretation.
            </p>
          </div>

          {/* Quick Prompt Pills */}
          <div className="flex flex-wrap gap-2">
            {[
              'What was approved on 3 January?',
              'What did the system know on 3 January?',
              'What did the system know on 7 January?',
              'What was the approved budget on 12 January?',
              'What was the approval state on 16 January?',
              'When did the system discover the old report?',
              'Does the old report represent the current approval state?',
            ].map((p, i) => (
              <button
                key={i}
                onClick={() => {
                  setQueryText(p);
                  handleAskQuestion(p);
                }}
                className="px-2.5 py-1 text-[11px] bg-slate-100 hover:bg-indigo-50 hover:text-indigo-700 text-slate-700 rounded-lg transition-all"
              >
                {p}
              </button>
            ))}
          </div>

          {/* Input Box */}
          <div className="flex gap-3">
            <div className="relative flex-1">
              <input
                type="text"
                value={queryText}
                onChange={(e) => setQueryText(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && handleAskQuestion()}
                placeholder="Ask a historical question (e.g. 'What was the approved budget on 12 January?')"
                className="w-full pl-9 pr-4 py-2.5 text-xs bg-slate-50 border border-slate-300 rounded-xl text-slate-900 focus:ring-2 focus:ring-indigo-500"
              />
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
            </div>
            <button
              onClick={() => handleAskQuestion()}
              disabled={loadingQa}
              className="px-5 py-2.5 bg-indigo-600 hover:bg-indigo-700 text-white font-semibold text-xs rounded-xl transition-all shadow-xs"
            >
              Ask AI
            </button>
          </div>

          {loadingQa && <LoadingState message="Querying bitemporal engine and synthesizing answer..." />}

          {!loadingQa && qaAnswer && (
            <div className="p-5 rounded-2xl bg-indigo-50/50 border border-indigo-100 space-y-4">
              <div className="flex items-center justify-between border-b border-indigo-100/60 pb-3">
                <div className="flex items-center gap-2">
                  <span
                    className={`px-2.5 py-0.5 rounded text-[10px] font-bold ${
                      qaAnswer.uncertainty_status === 'CONFIDENTLY_SUPPORTED'
                        ? 'bg-emerald-100 text-emerald-800'
                        : qaAnswer.uncertainty_status === 'REVOKED'
                        ? 'bg-rose-100 text-rose-800'
                        : 'bg-amber-100 text-amber-800'
                    }`}
                  >
                    {qaAnswer.uncertainty_status}
                  </span>
                  <span className="text-xs text-indigo-900 font-semibold">
                    Subject: {qaAnswer.subject_entity_id}
                  </span>
                </div>
                <div className="text-[11px] text-indigo-700">
                  {qaAnswer.interpreted_valid_date && (
                    <span>Valid Date: {new Date(qaAnswer.interpreted_valid_date).toLocaleDateString()}</span>
                  )}
                  {qaAnswer.interpreted_known_at_date && (
                    <span className="ml-3">
                      Known-At Date: {new Date(qaAnswer.interpreted_known_at_date).toLocaleDateString()}
                    </span>
                  )}
                </div>
              </div>

              <div className="text-xs text-slate-800 leading-relaxed whitespace-pre-line font-sans">
                {qaAnswer.answer_text}
              </div>

              {qaAnswer.citations.length > 0 && (
                <div className="pt-2 border-t border-indigo-100/60">
                  <h4 className="text-[11px] font-bold text-indigo-900 mb-1.5">Evidence Citations:</h4>
                  <div className="space-y-1">
                    {qaAnswer.citations.map((c, i) => (
                      <div key={i} className="text-[11px] text-slate-600">
                        • {c.predicate}: {c.value} (Doc: {c.source_document_id || 'N/A'})
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
