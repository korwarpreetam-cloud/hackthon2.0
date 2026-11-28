import React, { useState, useEffect } from 'react';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { LoadingState } from '../components/common/LoadingState';
import { EmptyState } from '../components/common/EmptyState';
import {
  CheckSquare,
  AlertTriangle,
  UserCheck,
  CheckCircle2,
  Clock,
  ShieldAlert,
  MessageSquare,
  X,
} from 'lucide-react';

export const ReviewCenterPage: React.FC = () => {
  const { userId } = useAuth();
  const [tasks, setTasks] = useState<any[]>([]);
  const [filterStatus, setFilterStatus] = useState<string>('PENDING');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Modal State for resolving tasks
  const [resolvingTaskId, setResolvingTaskId] = useState<string | null>(null);
  const [resolutionDecision, setResolutionDecision] = useState<string>('ACCEPTED_WITH_EVIDENCE');
  const [reviewerComments, setReviewerComments] = useState<string>('');
  const [submittingResolution, setSubmittingResolution] = useState<boolean>(false);

  useEffect(() => {
    loadTasks();
  }, [filterStatus]);

  const loadTasks = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.listReviewTasks(filterStatus === 'ALL' ? undefined : filterStatus);
      setTasks(data || []);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const handleAssignToMe = async (taskId: string) => {
    try {
      await api.assignReviewTask(taskId, userId);
      loadTasks();
    } catch (err: any) {
      alert(`Assignment failed: ${err.message}`);
    }
  };

  const handleResolveTask = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!resolvingTaskId) return;

    setSubmittingResolution(true);
    try {
      await api.resolveReviewTask(resolvingTaskId, resolutionDecision, reviewerComments);
      setResolvingTaskId(null);
      setReviewerComments('');
      loadTasks();
    } catch (err: any) {
      alert(`Resolution failed: ${err.message}`);
    } finally {
      setSubmittingResolution(false);
    }
  };

  return (
    <div className="space-y-6 max-w-7xl mx-auto pb-12">
      {/* Header */}
      <div>
        <h2 className="text-xl font-bold text-slate-900 tracking-tight">Human Review Center</h2>
        <p className="text-xs text-slate-500 mt-1">
          Review workspace for resolving conflicting claims, unverified approvals, broken evidence, and organizational ambiguity with full audit logging.
        </p>
      </div>

      {/* Filter Tabs */}
      <div className="flex items-center gap-2 border-b border-slate-200 pb-2 text-xs">
        <button
          onClick={() => setFilterStatus('PENDING')}
          className={`px-3 py-1.5 rounded-lg font-semibold transition-colors ${
            filterStatus === 'PENDING'
              ? 'bg-brand-600 text-white shadow-sm'
              : 'text-slate-600 hover:bg-slate-100'
          }`}
        >
          Pending Review
        </button>
        <button
          onClick={() => setFilterStatus('RESOLVED')}
          className={`px-3 py-1.5 rounded-lg font-semibold transition-colors ${
            filterStatus === 'RESOLVED'
              ? 'bg-brand-600 text-white shadow-sm'
              : 'text-slate-600 hover:bg-slate-100'
          }`}
        >
          Resolved Audit Log
        </button>
        <button
          onClick={() => setFilterStatus('ALL')}
          className={`px-3 py-1.5 rounded-lg font-semibold transition-colors ${
            filterStatus === 'ALL'
              ? 'bg-brand-600 text-white shadow-sm'
              : 'text-slate-600 hover:bg-slate-100'
          }`}
        >
          All Tasks
        </button>
      </div>

      {loading ? (
        <LoadingState message="Loading review tasks from validation queue..." />
      ) : error ? (
        <div className="p-6 bg-rose-50 border border-rose-200 rounded-xl text-rose-800 text-xs">
          Failed to load review tasks: {error}
        </div>
      ) : tasks.length === 0 ? (
        <EmptyState
          title="No Review Tasks Found"
          description={
            filterStatus === 'PENDING'
              ? 'All organizational knowledge verification items are clean. Zero pending review bottlenecks.'
              : 'No review items found under active filter.'
          }
          icon={<CheckCircle2 className="w-8 h-8 text-emerald-600" />}
        />
      ) : (
        <div className="space-y-4">
          {tasks.map((task) => (
            <div
              key={task.id}
              className="p-5 bg-white rounded-xl border border-slate-200 shadow-sm space-y-3"
            >
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span
                    className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase ${
                      task.priority === 'URGENT' || task.priority === 'HIGH'
                        ? 'bg-rose-100 text-rose-800'
                        : 'bg-amber-100 text-amber-800'
                    }`}
                  >
                    {task.priority || 'NORMAL'} Priority
                  </span>
                  <span className="text-xs font-mono font-bold text-slate-500">
                    Type: {task.target_record_type}
                  </span>
                </div>

                <div className="flex items-center gap-2 text-xs">
                  <span
                    className={`font-semibold px-2 py-0.5 rounded ${
                      task.status === 'RESOLVED'
                        ? 'bg-emerald-50 text-emerald-700'
                        : 'bg-purple-50 text-purple-700'
                    }`}
                  >
                    {task.status}
                  </span>
                </div>
              </div>

              <div>
                <h4 className="text-sm font-semibold text-slate-900 leading-snug">
                  {task.reason}
                </h4>
                <div className="mt-1 text-xs text-slate-500">
                  Target Record ID: <span className="font-mono text-slate-700">{task.target_record_id}</span>
                </div>
              </div>

              {task.status === 'RESOLVED' && (
                <div className="p-3 bg-slate-50 border border-slate-200 rounded-lg text-xs space-y-1">
                  <span className="font-bold text-slate-700">Resolution Decision: {task.resolution_decision}</span>
                  {task.reviewer_comments && (
                    <p className="text-slate-600 italic">"{task.reviewer_comments}"</p>
                  )}
                  <span className="text-[10px] text-slate-400 block">
                    Resolved at: {task.resolved_at ? new Date(task.resolved_at).toLocaleString() : 'Recorded'}
                  </span>
                </div>
              )}

              {task.status !== 'RESOLVED' && (
                <div className="pt-2 border-t border-slate-100 flex items-center justify-between text-xs">
                  <div className="text-slate-500">
                    Assignee: <strong className="text-slate-700">{task.assigned_to || 'Unassigned'}</strong>
                  </div>
                  <div className="flex items-center gap-2">
                    {!task.assigned_to && (
                      <button
                        onClick={() => handleAssignToMe(task.id)}
                        className="px-3 py-1.5 bg-slate-100 hover:bg-slate-200 text-slate-700 font-medium rounded-lg transition-colors flex items-center gap-1"
                      >
                        <UserCheck className="w-3.5 h-3.5" />
                        Assign to Me
                      </button>
                    )}
                    <button
                      onClick={() => setResolvingTaskId(task.id)}
                      className="px-3 py-1.5 bg-brand-600 hover:bg-brand-700 text-white font-semibold rounded-lg shadow-sm transition-colors flex items-center gap-1"
                    >
                      <CheckCircle2 className="w-3.5 h-3.5" />
                      Resolve Task
                    </button>
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {/* Resolution Modal */}
      {resolvingTaskId && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/50 backdrop-blur-sm">
          <div className="w-full max-w-lg bg-white rounded-xl shadow-2xl border border-slate-200 overflow-hidden">
            <div className="flex items-center justify-between px-6 py-4 border-b border-slate-200 bg-slate-50">
              <h3 className="text-sm font-bold text-slate-900">Resolve Human Review Task</h3>
              <button
                onClick={() => setResolvingTaskId(null)}
                className="text-slate-400 hover:text-slate-600"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleResolveTask} className="p-6 space-y-4 text-xs">
              <div>
                <label className="font-semibold text-slate-700 block mb-1">
                  Resolution Decision
                </label>
                <select
                  value={resolutionDecision}
                  onChange={(e) => setResolutionDecision(e.target.value)}
                  className="w-full p-2.5 bg-slate-50 border border-slate-300 rounded-lg text-slate-800 font-medium focus:outline-none focus:ring-2 focus:ring-brand-500"
                >
                  <option value="ACCEPTED_WITH_EVIDENCE">Accept with verified evidence</option>
                  <option value="REJECTED_UNGROUNDED">Reject as ungrounded / unsupported</option>
                  <option value="SUPERSEDED_BY_NEWER">Mark superseded by newer evidence</option>
                  <option value="ESCALATED_TO_MANAGEMENT">Escalate to executive review</option>
                </select>
              </div>

              <div>
                <label className="font-semibold text-slate-700 block mb-1">
                  Audit Notes & Reviewer Comments
                </label>
                <textarea
                  rows={4}
                  placeholder="Explain resolution rationale, cite corroborating memos or meeting notes..."
                  value={reviewerComments}
                  onChange={(e) => setReviewerComments(e.target.value)}
                  className="w-full p-3 bg-slate-50 border border-slate-300 rounded-lg text-slate-800 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-brand-500"
                />
              </div>

              <div className="pt-2 flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setResolvingTaskId(null)}
                  className="px-4 py-2 bg-slate-100 hover:bg-slate-200 text-slate-700 font-semibold rounded-lg"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submittingResolution}
                  className="px-4 py-2 bg-brand-600 hover:bg-brand-700 disabled:bg-slate-300 text-white font-semibold rounded-lg shadow-sm"
                >
                  {submittingResolution ? 'Submitting...' : 'Confirm Resolution'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
