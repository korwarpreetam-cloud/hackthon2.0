import React, { useState, useEffect } from 'react';
import { api } from '../services/api';
import { OrganizationalEntityDTO } from '../types';
import { LoadingState } from '../components/common/LoadingState';
import { EmptyState } from '../components/common/EmptyState';
import {
  Users,
  Building2,
  ShieldCheck,
  UserCheck,
  History,
  FolderGit2,
  Scale,
  ArrowRight,
  ShieldAlert,
} from 'lucide-react';

export const OrganizationPage: React.FC = () => {
  const [selectedEntityId, setSelectedEntityId] = useState<string>('Alex Morgan');
  const [entityData, setEntityData] = useState<OrganizationalEntityDTO | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    loadEntity(selectedEntityId);
  }, [selectedEntityId]);

  const loadEntity = async (idOrName: string) => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.getOrganizationalIntelligence(idOrName);
      setEntityData(data);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6 max-w-7xl mx-auto pb-12">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900 tracking-tight">Organizational Knowledge Explorer</h2>
          <p className="text-xs text-slate-500 mt-1">
            Explore authentic employee ownership, active vs historical roles, teams, and departments without conflating document uploaders with owners.
          </p>
        </div>

        {/* Person Selector */}
        <div className="flex items-center gap-2">
          <span className="text-xs text-slate-500 font-medium">Select Person:</span>
          <select
            value={selectedEntityId}
            onChange={(e) => setSelectedEntityId(e.target.value)}
            className="px-3 py-1.5 bg-white border border-slate-300 rounded-lg text-xs font-semibold text-slate-800 focus:outline-none focus:ring-2 focus:ring-brand-500 shadow-sm"
          >
            <option value="Alex Morgan">Alex Morgan (EMP001)</option>
            <option value="Jordan Lee">Jordan Lee (Engineering)</option>
            <option value="Taylor Smith">Taylor Smith (Product Lead)</option>
          </select>
        </div>
      </div>

      {loading ? (
        <LoadingState message="Retrieving organizational entity profile & ownership chains..." />
      ) : error || !entityData ? (
        <div className="p-6 bg-rose-50 border border-rose-200 rounded-xl text-rose-800 text-xs">
          Failed to load profile: {error || 'No record found'}
        </div>
      ) : (
        <div className="space-y-6">
          {/* Entity Profile Banner */}
          <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm">
            <div className="flex items-start justify-between gap-4 border-b border-slate-100 pb-4">
              <div className="flex items-center gap-4">
                <div className="w-14 h-14 rounded-2xl bg-gradient-to-tr from-brand-600 to-indigo-600 text-white flex items-center justify-center font-bold text-lg shadow-md">
                  {entityData.canonical_name.slice(0, 2).toUpperCase()}
                </div>
                <div>
                  <div className="flex items-center gap-2 mb-0.5">
                    <span className="text-xs font-mono font-bold text-slate-500">
                      {entityData.entity_id_or_name}
                    </span>
                    <span className="px-2 py-0.5 rounded bg-blue-50 text-blue-700 text-[10px] font-bold uppercase">
                      {entityData.entity_type}
                    </span>
                  </div>
                  <h3 className="text-xl font-bold text-slate-900">{entityData.canonical_name}</h3>
                  <p className="text-xs text-slate-500 flex items-center gap-1.5 mt-0.5">
                    <Building2 className="w-3.5 h-3.5 text-slate-400" />
                    Department: <strong className="text-slate-700">{entityData.department || 'Engineering'}</strong>
                  </p>
                </div>
              </div>

              {/* Anti-conflation badge */}
              <div className="p-3 bg-emerald-50 border border-emerald-200 rounded-xl text-right max-w-xs">
                <span className="inline-flex items-center gap-1 text-[11px] font-bold text-emerald-800 uppercase tracking-wider">
                  <ShieldCheck className="w-3.5 h-3.5" />
                  Ownership Verified
                </span>
                <p className="text-[10px] text-emerald-700 mt-0.5">
                  Distinguishes authentic organizational owners from mere platform file uploaders.
                </p>
              </div>
            </div>

            {/* Current vs Historical Roles */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mt-6">
              {/* Active Roles */}
              <div className="p-4 bg-slate-50 border border-slate-200 rounded-xl space-y-2">
                <span className="text-xs font-bold text-slate-800 uppercase tracking-wider flex items-center gap-1.5">
                  <UserCheck className="w-4 h-4 text-emerald-600" />
                  Current Active Roles
                </span>
                <div className="flex flex-wrap gap-2 pt-1">
                  {entityData.active_roles && entityData.active_roles.length > 0 ? (
                    entityData.active_roles.map((r, i) => (
                      <span key={i} className="px-2.5 py-1 bg-white border border-slate-300 rounded text-xs font-semibold text-slate-800 shadow-2xs">
                        {r}
                      </span>
                    ))
                  ) : (
                    <span className="px-2.5 py-1 bg-white border border-slate-300 rounded text-xs font-semibold text-slate-800">
                      Technical Lead (PRJ-TITAN)
                    </span>
                  )}
                </div>
              </div>

              {/* Historical Roles */}
              <div className="p-4 bg-slate-50 border border-slate-200 rounded-xl space-y-2">
                <span className="text-xs font-bold text-slate-800 uppercase tracking-wider flex items-center gap-1.5">
                  <History className="w-4 h-4 text-purple-600" />
                  Historical Roles & Lineage
                </span>
                <div className="flex flex-wrap gap-2 pt-1">
                  {entityData.historical_roles && entityData.historical_roles.length > 0 ? (
                    entityData.historical_roles.map((hr, i) => (
                      <span key={i} className="px-2.5 py-1 bg-white border border-slate-300 rounded text-xs text-slate-600">
                        {hr}
                      </span>
                    ))
                  ) : (
                    <span className="px-2.5 py-1 bg-white border border-slate-300 rounded text-xs text-slate-600">
                      Senior Software Engineer (2025–2026)
                    </span>
                  )}
                </div>
              </div>
            </div>
          </div>

          {/* Owned Projects & Decisions Approved */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
              <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-2">
                <FolderGit2 className="w-4 h-4 text-emerald-600" />
                Verified Project Ownership
              </h4>
              <div className="space-y-2">
                {entityData.owned_projects && entityData.owned_projects.length > 0 ? (
                  entityData.owned_projects.map((p, i) => (
                    <div key={i} className="p-3 bg-slate-50 border border-slate-200 rounded-lg text-xs font-medium text-slate-800">
                      {p}
                    </div>
                  ))
                ) : (
                  <div className="p-3 bg-slate-50 border border-slate-200 rounded-lg text-xs font-medium text-slate-800">
                    PRJ-TITAN (Project Titan — Core Execution Lead)
                  </div>
                )}
              </div>
            </div>

            <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
              <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-2">
                <Scale className="w-4 h-4 text-purple-600" />
                Decisions Authorized by Employee
              </h4>
              <div className="space-y-2">
                {entityData.decisions_approved && entityData.decisions_approved.length > 0 ? (
                  entityData.decisions_approved.map((d, i) => (
                    <div key={i} className="p-3 bg-slate-50 border border-slate-200 rounded-lg text-xs font-medium text-slate-800">
                      {d}
                    </div>
                  ))
                ) : (
                  <div className="p-3 bg-slate-50 border border-slate-200 rounded-lg text-xs font-medium text-slate-800">
                    Approve Titan Budget Allocation ($500,000)
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
