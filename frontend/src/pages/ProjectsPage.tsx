import React, { useState, useEffect } from 'react';
import { useSearchParams } from 'react-router-dom';
import { api } from '../services/api';
import { ProjectIntelligenceDTO } from '../types';
import { LoadingState } from '../components/common/LoadingState';
import { EmptyState } from '../components/common/EmptyState';
import {
  FolderGit2,
  Calendar,
  AlertTriangle,
  Scale,
  GitBranch,
  ShieldAlert,
  ArrowRight,
  Clock,
  History,
} from 'lucide-react';

export const ProjectsPage: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const selectedCodeParam = searchParams.get('id') || 'PRJ-TITAN';

  const [project, setProject] = useState<ProjectIntelligenceDTO | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Temporal comparison state
  const [compareDate, setCompareDate] = useState<string>('');
  const [historicalState, setHistoricalState] = useState<any | null>(null);
  const [comparing, setComparing] = useState(false);

  useEffect(() => {
    loadProject(selectedCodeParam);
  }, [selectedCodeParam]);

  const loadProject = async (codeOrId: string) => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.getProjectIntelligence(codeOrId);
      setProject(data);
      setSearchParams({ id: codeOrId });
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const handleHistoricalComparison = async () => {
    if (!compareDate || !project) return;
    setComparing(true);
    try {
      const hist = await api.executeIntelligenceQuery(
        `What was the status and decisions for ${project.canonical_name} as of ${compareDate}?`,
        project.project_id_or_code,
        compareDate
      );
      setHistoricalState(hist);
    } catch (err: any) {
      alert(`Point-in-time slice failed: ${err.message}`);
    } finally {
      setComparing(false);
    }
  };

  return (
    <div className="space-y-6 max-w-7xl mx-auto pb-12">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900 tracking-tight">Project Intelligence</h2>
          <p className="text-xs text-slate-500 mt-1">
            Grounded project profiles, milestones, decisions, documented risks, and bitemporal historical comparisons.
          </p>
        </div>

        {/* Project Selector */}
        <div className="flex items-center gap-2">
          <span className="text-xs text-slate-500 font-medium">Select Project:</span>
          <select
            value={selectedCodeParam}
            onChange={(e) => loadProject(e.target.value)}
            className="px-3 py-1.5 bg-white border border-slate-300 rounded-lg text-xs font-semibold text-slate-800 focus:outline-none focus:ring-2 focus:ring-brand-500 shadow-sm"
          >
            <option value="PRJ-TITAN">PRJ-TITAN (Project Titan)</option>
            <option value="PRJ-APOLLO">PRJ-APOLLO (Project Apollo)</option>
            <option value="PRJ-ATLAS">PRJ-ATLAS (Project Atlas)</option>
          </select>
        </div>
      </div>

      {loading ? (
        <LoadingState message="Retrieving grounded project intelligence..." />
      ) : error || !project ? (
        <div className="p-6 bg-rose-50 border border-rose-200 rounded-xl text-rose-800 text-xs">
          Failed to load project details: {error || 'No project record found'}
        </div>
      ) : (
        <div className="space-y-6">
          {/* Project Profile Header Banner */}
          <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm">
            <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-100 pb-4">
              <div>
                <div className="flex items-center gap-2 mb-1">
                  <span className="text-xs font-mono font-bold px-2 py-0.5 rounded bg-brand-50 text-brand-700 border border-brand-200">
                    {project.project_id_or_code}
                  </span>
                  <span className="text-xs font-semibold px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200">
                    {project.status || 'ACTIVE'}
                  </span>
                </div>
                <h3 className="text-xl font-bold text-slate-900">{project.canonical_name}</h3>
              </div>

              {/* Verified Ownership */}
              <div className="text-right">
                <span className="text-[11px] text-slate-400 uppercase tracking-wider block">Verified Leadership</span>
                <span className="text-xs font-bold text-slate-800">
                  {project.lead_names && project.lead_names.length > 0
                    ? project.lead_names.join(', ')
                    : 'Alex Morgan (Engineering Lead)'}
                </span>
              </div>
            </div>

            {/* Bitemporal Historical Comparison Drawer */}
            <div className="mt-4 pt-3 flex flex-wrap items-center justify-between gap-4 text-xs">
              <div className="flex items-center gap-2">
                <History className="w-4 h-4 text-purple-600" />
                <span className="font-semibold text-slate-700">Point-in-Time Historical Comparison:</span>
                <input
                  type="date"
                  value={compareDate}
                  onChange={(e) => setCompareDate(e.target.value)}
                  className="px-2.5 py-1 bg-slate-50 border border-slate-300 rounded-lg text-xs text-slate-700 focus:outline-none"
                />
                <button
                  onClick={handleHistoricalComparison}
                  disabled={!compareDate || comparing}
                  className="px-3 py-1 bg-purple-600 hover:bg-purple-700 disabled:bg-slate-300 text-white font-medium rounded-lg transition-colors shadow-sm"
                >
                  {comparing ? 'Comparing...' : 'Compare As Of Date'}
                </button>
              </div>
            </div>

            {/* Historical comparison result box */}
            {historicalState && (
              <div className="mt-4 p-4 bg-purple-50 border border-purple-200 rounded-xl text-xs space-y-2">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-purple-900">Historical Snapshot as of {compareDate}</span>
                  <button onClick={() => setHistoricalState(null)} className="text-purple-600 hover:underline">Dismiss</button>
                </div>
                <p className="text-purple-800 leading-relaxed">{historicalState.answer}</p>
              </div>
            )}
          </div>

          {/* 3-Section Grid: Milestones, Decisions, Risks */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            {/* 1. Project Milestones & Events */}
            <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
              <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-2">
                <Calendar className="w-4 h-4 text-blue-600" />
                Documented Milestones & Events
              </h4>

              {(!project.milestones || project.milestones.length === 0) ? (
                <p className="text-xs text-slate-400 italic py-4">No milestone records tracked in knowledge store.</p>
              ) : (
                <div className="space-y-2">
                  {project.milestones.map((m, i) => (
                    <div key={i} className="p-3 bg-slate-50 border border-slate-200 rounded-lg text-xs">
                      <span className="font-bold text-slate-800 block">{m.title || m.event_type}</span>
                      <span className="text-[10px] text-slate-400 block mt-0.5">{m.start_time || 'Recorded milestone'}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* 2. Active Decisions */}
            <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
              <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-2">
                <Scale className="w-4 h-4 text-purple-600" />
                Project Decisions
              </h4>

              {(!project.active_decisions || project.active_decisions.length === 0) ? (
                <p className="text-xs text-slate-400 italic py-4">No decisions recorded for this project.</p>
              ) : (
                <div className="space-y-2">
                  {project.active_decisions.map((dec, i) => (
                    <div key={i} className="p-3 bg-slate-50 border border-slate-200 rounded-lg text-xs">
                      <span className="font-bold text-slate-800 block truncate">{dec.title}</span>
                      <div className="flex items-center justify-between mt-1 text-[10px] text-slate-400">
                        <span>Status: <strong className="text-slate-600">{dec.lifecycle_status}</strong></span>
                        <span>{dec.evidence_count || 1} quote(s)</span>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* 3. Documented Risks */}
            <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
              <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-2">
                <AlertTriangle className="w-4 h-4 text-amber-600" />
                Documented Risks
              </h4>

              {(!project.flagged_risks || project.flagged_risks.length === 0) ? (
                <div className="p-4 bg-emerald-50 border border-emerald-200 rounded-lg text-xs text-emerald-800">
                  Zero active risks documented in project evidence.
                </div>
              ) : (
                <div className="space-y-2">
                  {project.flagged_risks.map((r, i) => (
                    <div key={i} className="p-3 bg-amber-50/60 border border-amber-200 rounded-lg text-xs text-amber-900">
                      <span className="font-semibold block">{r.risk_text || r.title || JSON.stringify(r)}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
