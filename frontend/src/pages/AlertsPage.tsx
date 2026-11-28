import React, { useState, useEffect } from 'react';
import { api } from '../services/api';
import { NotificationDTO } from '../types';
import { LoadingState } from '../components/common/LoadingState';
import { EmptyState } from '../components/common/EmptyState';
import {
  Bell,
  AlertTriangle,
  Scale,
  CheckCircle2,
  AlertCircle,
  Clock,
  Check,
} from 'lucide-react';

export const AlertsPage: React.FC = () => {
  const [notifications, setNotifications] = useState<NotificationDTO[]>([]);
  const [filterCategory, setFilterCategory] = useState<string>('ALL');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    loadNotifications();
  }, []);

  const loadNotifications = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.getNotifications();
      setNotifications(data || []);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const handleMarkRead = async (id: string) => {
    try {
      await api.markNotificationRead(id);
      setNotifications((prev) =>
        prev.map((n) => (n.id === id ? { ...n, is_read: true } : n))
      );
    } catch (_) {}
  };

  const filtered = notifications.filter((n) => {
    if (filterCategory === 'ALL') return true;
    return n.category === filterCategory;
  });

  return (
    <div className="space-y-6 max-w-5xl mx-auto pb-12">
      {/* Header */}
      <div>
        <h2 className="text-xl font-bold text-slate-900 tracking-tight">Alerts & Organizational Activity</h2>
        <p className="text-xs text-slate-500 mt-1">
          Stay informed about decision reversals, newly detected contradictions, authority limit exceptions, and assigned review requests.
        </p>
      </div>

      {/* Filter Tabs */}
      <div className="flex flex-wrap items-center gap-2 border-b border-slate-200 pb-2 text-xs">
        {['ALL', 'DECISION', 'REVERSAL', 'CONFLICT', 'REVIEW'].map((cat) => (
          <button
            key={cat}
            onClick={() => setFilterCategory(cat)}
            className={`px-3 py-1.5 rounded-lg font-semibold transition-colors ${
              filterCategory === cat
                ? 'bg-brand-600 text-white shadow-sm'
                : 'text-slate-600 hover:bg-slate-100'
            }`}
          >
            {cat === 'ALL' ? 'All Alerts' : cat.charAt(0) + cat.slice(1).toLowerCase() + 's'}
          </button>
        ))}
      </div>

      {loading ? (
        <LoadingState message="Loading notifications & alerts feed..." />
      ) : error ? (
        <div className="p-6 bg-rose-50 border border-rose-200 rounded-xl text-rose-800 text-xs">
          Failed to load alerts: {error}
        </div>
      ) : filtered.length === 0 ? (
        <EmptyState
          title="No Alerts"
          description="Zero notifications matching active filter. Organizational events are current and synchronized."
          icon={<Bell className="w-8 h-8 text-slate-400" />}
        />
      ) : (
        <div className="space-y-3">
          {filtered.map((notif) => {
            const isAlert = notif.severity === 'ALERT';
            const isWarning = notif.severity === 'WARNING';
            return (
              <div
                key={notif.id}
                className={`p-4 rounded-xl border transition-all flex items-start gap-3.5 shadow-sm ${
                  notif.is_read
                    ? 'bg-white border-slate-200 opacity-70'
                    : isAlert
                    ? 'bg-rose-50/70 border-rose-300'
                    : isWarning
                    ? 'bg-amber-50/70 border-amber-300'
                    : 'bg-white border-slate-200'
                }`}
              >
                <div
                  className={`p-2 rounded-lg shrink-0 ${
                    isAlert
                      ? 'bg-rose-100 text-rose-700'
                      : isWarning
                      ? 'bg-amber-100 text-amber-700'
                      : 'bg-blue-100 text-blue-700'
                  }`}
                >
                  {isAlert ? (
                    <AlertTriangle className="w-4 h-4" />
                  ) : isWarning ? (
                    <AlertCircle className="w-4 h-4" />
                  ) : (
                    <Scale className="w-4 h-4" />
                  )}
                </div>

                <div className="flex-1 min-w-0">
                  <div className="flex items-center justify-between gap-2 mb-1">
                    <span className="font-semibold text-xs text-slate-900">{notif.title}</span>
                    <span className="text-[10px] text-slate-400 font-mono">
                      {new Date(notif.timestamp).toLocaleString()}
                    </span>
                  </div>
                  <p className="text-xs text-slate-600 leading-relaxed">{notif.message}</p>
                </div>

                {!notif.is_read && (
                  <button
                    onClick={() => handleMarkRead(notif.id)}
                    className="p-1.5 text-slate-400 hover:text-brand-600 rounded-lg hover:bg-slate-100 transition-colors"
                    title="Mark as read"
                  >
                    <Check className="w-4 h-4" />
                  </button>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
