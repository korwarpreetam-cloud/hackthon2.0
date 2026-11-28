import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../services/api';
import { OverviewDashboardResponse } from '../types';
import { LoadingState } from '../components/common/LoadingState';
import { ValidationBadge } from '../components/common/ValidationBadge';
import {
  FileText,
  Database,
  Scale,
  FolderGit2,
  CheckCircle2,
  Clock,
  AlertTriangle,
  Activity,
  ArrowRight,
  ShieldAlert,
  HelpCircle,
} from 'lucide-react';

export const OverviewPage: React.FC = () => {
  const [data, setData] = useState<OverviewDashboardResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const navigate = useNavigate();

  useEffect(() => {
    setLoading(true);
    api.getOverview()
      .then((res) => {
        setData(res);
        setError(null);
      })
      .catch((err) => {
        setError(err.message);
      })
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <LoadingState message="Loading organizational intelligence overview..." />;

  if (error || !data) {
    return (
      <div className="p-6 bg-rose-50 border border-rose-200 rounded-xl text-rose-800 text-sm">
        Failed to load overview: {error || 'No response from server'}
      </div>
    );
  }

  const { metrics, health, activities, recent_decisions, projects, personal_work_queue } = data;

  return (
    <div className="space-y-6 max-w-7xl mx-auto pb-12">
      {/* Page Title */}
      <div>
        <h2 className="text-xl font-bold text-slate-900 tracking-tight">Organizational Intelligence Overview</h2>
        <p className="text-xs text-slate-500 mt-1">
          Real-time organizational memory aggregated across verified documents, decisions, projects, and evidence.
        </p>
      </div>

      {/* Top Knowledge Metrics */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <div className="p-4 bg-white rounded-xl border border-slate-200 shadow-sm flex items-center gap-3">
          <div className="p-2.5 bg-blue-50 text-blue-600 rounded-lg">
            <FileText className="w-5 h-5" />
          </div>
          <div>
            <span className="text-xs text-slate-500 font-medium block">Total Documents</span>
            <span className="text-xl font-bold text-slate-900">{metrics.total_documents}</span>
          </div>
        </div>

        <div className="p-4 bg-white rounded-xl border border-slate-200 shadow-sm flex items-center gap-3">
          <div className="p-2.5 bg-indigo-50 text-indigo-600 rounded-lg">
            <Database className="w-5 h-5" />
          </div>
          <div>
            <span className="text-xs text-slate-500 font-medium block">Knowledge Records</span>
            <span className="text-xl font-bold text-slate-900">{metrics.total_knowledge_records}</span>
          </div>
        </div>

        <div className="p-4 bg-white rounded-xl border border-slate-200 shadow-sm flex items-center gap-3">
          <div className="p-2.5 bg-purple-50 text-purple-600 rounded-lg">
            <Scale className="w-5 h-5" />
          </div>
          <div>
            <span className="text-xs text-slate-500 font-medium block">Decisions Tracked</span>
            <span className="text-xl font-bold text-slate-900">{metrics.total_decisions}</span>
          </div>
        </div>

        <div className="p-4 bg-white rounded-xl border border-slate-200 shadow-sm flex items-center gap-3">
          <div className="p-2.5 bg-emerald-50 text-emerald-600 rounded-lg">
            <FolderGit2 className="w-5 h-5" />
          </div>
          <div>
            <span className="text-xs text-slate-500 font-medium block">Active Projects</span>
            <span className="text-xl font-bold text-slate-900">{metrics.total_projects}</span>
          </div>
        </div>
      </div>

      {/* Knowledge Health Banner */}
      <div className="p-5 bg-gradient-to-r from-slate-900 to-slate-800 text-white rounded-xl shadow-md border border-slate-700">
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2">
            <Activity className="w-5 h-5 text-brand-400" />
            <h3 className="font-semibold text-sm tracking-wide">Knowledge Store Integrity & Health</h3>
          </div>
          <button
            onClick={() => navigate('/reviews')}
            className="text-xs text-brand-300 hover:text-brand-200 inline-flex items-center gap-1 font-medium transition-colors"
          >
            Open Review Center <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 text-xs">
          <div className="p-3 bg-slate-800/80 rounded-lg border border-slate-700">
            <span className="text-slate-400 block mb-1">Active Conflicts</span>
            <span className={`text-base font-bold ${health.unresolved_conflicts > 0 ? 'text-rose-400' : 'text-emerald-400'}`}>
              {health.unresolved_conflicts} {health.unresolved_conflicts > 0 ? 'Detected' : 'Zero'}
            </span>
          </div>
          <div className="p-3 bg-slate-800/80 rounded-lg border border-slate-700">
            <span className="text-slate-400 block mb-1">Unverified Approvals</span>
            <span className={`text-base font-bold ${health.unverified_approvals > 0 ? 'text-amber-400' : 'text-emerald-400'}`}>
              {health.unverified_approvals}
            </span>
          </div>
          <div className="p-3 bg-slate-800/80 rounded-lg border border-slate-700">
            <span className="text-slate-400 block mb-1">Pending Human Reviews</span>
            <span className={`text-base font-bold ${health.pending_reviews > 0 ? 'text-purple-400' : 'text-slate-300'}`}>
              {health.pending_reviews} Tasks
            </span>
          </div>
          <div className="p-3 bg-slate-800/80 rounded-lg border border-slate-700">
            <span className="text-slate-400 block mb-1">Broken Provenance</span>
            <span className="text-base font-bold text-emerald-400">
              {health.broken_provenance} Issues
            </span>
          </div>
        </div>
      </div>

      {/* Main 2-column Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left Column (2 spans): Recent Important Decisions & Projects */}
        <div className="lg:col-span-2 space-y-6">
          {/* Important Decisions */}
          <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-5">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-sm font-semibold text-slate-800 flex items-center gap-2">
                <Scale className="w-4 h-4 text-purple-600" />
                Tracked Organizational Decisions
              </h3>
              <button
                onClick={() => navigate('/decisions')}
                className="text-xs text-brand-600 hover:text-brand-700 font-medium inline-flex items-center gap-1"
              >
                View all decisions <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>

            {recent_decisions.length === 0 ? (
              <p className="text-xs text-slate-400 py-6 text-center italic">No decisions recorded yet in knowledge store.</p>
            ) : (
              <div className="divide-y divide-slate-100">
                {recent_decisions.map((dec) => (
                  <div
                    key={dec.id}
                    onClick={() => navigate(`/decisions?id=${encodeURIComponent(dec.canonical_id || dec.id)}`)}
                    className="py-3 flex items-start justify-between gap-4 hover:bg-slate-50 cursor-pointer rounded-lg px-2 transition-colors"
                  >
                    <div>
                      <h4 className="text-xs font-semibold text-slate-800 hover:text-brand-600 transition-colors">
                        {dec.title}
                      </h4>
                      <div className="flex items-center gap-2 mt-1 text-[11px] text-slate-400">
                        {dec.project_id && <span>Project: <strong className="text-slate-600">{dec.project_id}</strong></span>}
                        <span>•</span>
                        <span>Stated: <span className="font-mono text-slate-600">{dec.stated_status}</span></span>
                      </div>
                    </div>
                    <div className="flex flex-col items-end gap-1 shrink-0">
                      <ValidationBadge status={dec.validation_status} size="sm" />
                      <span className="text-[10px] text-slate-400">
                        {dec.evidence_count} evidence quote(s)
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Active Projects Overview */}
          <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-5">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-sm font-semibold text-slate-800 flex items-center gap-2">
                <FolderGit2 className="w-4 h-4 text-emerald-600" />
                Projects Overview
              </h3>
              <button
                onClick={() => navigate('/projects')}
                className="text-xs text-brand-600 hover:text-brand-700 font-medium inline-flex items-center gap-1"
              >
                Explore projects <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>

            {projects.length === 0 ? (
              <p className="text-xs text-slate-400 py-6 text-center italic">No projects registered.</p>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {projects.map((p) => (
                  <div
                    key={p.id}
                    onClick={() => navigate(`/projects?id=${encodeURIComponent(p.project_code || p.id)}`)}
                    className="p-3 bg-slate-50 hover:bg-slate-100/80 border border-slate-200 rounded-lg cursor-pointer transition-colors"
                  >
                    <div className="flex items-center justify-between mb-1">
                      <span className="text-xs font-bold text-slate-800">{p.canonical_name}</span>
                      <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-emerald-100 text-emerald-800">
                        {p.status || 'ACTIVE'}
                      </span>
                    </div>
                    <div className="text-[11px] text-slate-500 flex justify-between mt-2">
                      <span>Code: {p.project_code}</span>
                      <span>{p.record_count} Knowledge Record(s)</span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Right Column (1 span): Personal Work Queue & Recent Activity */}
        <div className="space-y-6">
          {/* Personal Work Queue */}
          <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-5">
            <h3 className="text-sm font-semibold text-slate-800 mb-3 flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 text-brand-600" />
              My Work Queue
            </h3>
            {personal_work_queue.length === 0 ? (
              <div className="p-4 bg-emerald-50 border border-emerald-200 rounded-lg text-emerald-800 text-xs text-center">
                All assigned review items resolved! Zero pending bottlenecks.
              </div>
            ) : (
              <div className="space-y-2">
                {personal_work_queue.map((task) => (
                  <div
                    key={task.task_id}
                    onClick={() => navigate(`/reviews?id=${task.task_id}`)}
                    className="p-3 bg-slate-50 hover:bg-slate-100 border border-slate-200 rounded-lg cursor-pointer text-xs"
                  >
                    <div className="flex items-center justify-between mb-1">
                      <span className="font-semibold text-slate-800 truncate">{task.target_record_type}</span>
                      <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-amber-100 text-amber-800">
                        {task.priority}
                      </span>
                    </div>
                    <p className="text-slate-600 line-clamp-2 mb-1">{task.reason}</p>
                    <span className="text-[10px] text-brand-600 font-medium">Review & resolve →</span>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Recent Organizational Activity Feed */}
          <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-5">
            <h3 className="text-sm font-semibold text-slate-800 mb-3 flex items-center gap-2">
              <Clock className="w-4 h-4 text-slate-500" />
              Recent Activity Feed
            </h3>
            <div className="space-y-3">
              {activities.length === 0 ? (
                <p className="text-xs text-slate-400 py-4 text-center italic">No recent activity recorded.</p>
              ) : (
                activities.slice(0, 6).map((act) => (
                  <div key={act.id} className="flex items-start gap-3 text-xs border-b border-slate-100 pb-2.5 last:border-none">
                    <div className="w-2 h-2 rounded-full bg-brand-500 mt-1.5 shrink-0"></div>
                    <div className="flex-1 min-w-0">
                      <p className="font-semibold text-slate-800 truncate">{act.title}</p>
                      <p className="text-[11px] text-slate-500 line-clamp-1">{act.description}</p>
                      <span className="text-[10px] text-slate-400 mt-0.5 block">
                        {new Date(act.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                      </span>
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
