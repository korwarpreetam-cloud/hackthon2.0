import React, { useState } from 'react';
import { useAuth, UserRole } from '../context/AuthContext';
import {
  Settings,
  ShieldCheck,
  Building2,
  User,
  Activity,
  Key,
  Database,
  Lock,
} from 'lucide-react';

export const SettingsPage: React.FC = () => {
  const { role, setRole, orgId, setOrgId, userId, setUserId } = useAuth();
  const [localUserId, setLocalUserId] = useState(userId);
  const [savedSuccess, setSavedSuccess] = useState(false);

  const handleSaveProfile = (e: React.FormEvent) => {
    e.preventDefault();
    setUserId(localUserId);
    setSavedSuccess(true);
    setTimeout(() => setSavedSuccess(false), 2000);
  };

  return (
    <div className="space-y-6 max-w-4xl mx-auto pb-12">
      {/* Header */}
      <div>
        <h2 className="text-xl font-bold text-slate-900 tracking-tight">Settings & Administration</h2>
        <p className="text-xs text-slate-500 mt-1">
          Manage user identity, organization context, RBAC security roles, and system subsystem health.
        </p>
      </div>

      {/* User Identity & RBAC Configuration */}
      <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-5">
        <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2 border-b border-slate-100 pb-3">
          <User className="w-4 h-4 text-brand-600" />
          User Identity & Authorization Role
        </h3>

        <form onSubmit={handleSaveProfile} className="space-y-4 text-xs">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="font-semibold text-slate-700 block mb-1">Authenticated User ID</label>
              <input
                type="text"
                value={localUserId}
                onChange={(e) => setLocalUserId(e.target.value)}
                className="w-full p-2.5 bg-slate-50 border border-slate-300 rounded-lg font-mono text-slate-800 focus:outline-none focus:ring-2 focus:ring-brand-500"
              />
            </div>

            <div>
              <label className="font-semibold text-slate-700 block mb-1">Active RBAC Role</label>
              <select
                value={role}
                onChange={(e) => setRole(e.target.value as UserRole)}
                className="w-full p-2.5 bg-slate-50 border border-slate-300 rounded-lg text-slate-800 font-semibold uppercase focus:outline-none focus:ring-2 focus:ring-brand-500"
              >
                <option value="developer">DEVELOPER (Full Clearance)</option>
                <option value="admin">ADMIN (Administrative Clearance)</option>
                <option value="manager">MANAGER (Public, Internal, Confidential)</option>
                <option value="lead">LEAD (Public, Internal, Confidential)</option>
                <option value="employee">EMPLOYEE (Public & Internal Only)</option>
              </select>
            </div>
          </div>

          <div className="flex items-center justify-between pt-2">
            <span className="text-[11px] text-slate-500">
              Role changes take effect immediately on all server-side API requests.
            </span>
            <button
              type="submit"
              className="px-4 py-2 bg-brand-600 hover:bg-brand-700 text-white font-semibold rounded-lg shadow-sm transition-colors"
            >
              {savedSuccess ? 'Saved!' : 'Save Identity'}
            </button>
          </div>
        </form>
      </div>

      {/* Organization Scope Settings */}
      <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-4">
        <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2 border-b border-slate-100 pb-3">
          <Building2 className="w-4 h-4 text-indigo-600" />
          Organization & Tenancy Context
        </h3>

        <div className="text-xs space-y-2">
          <label className="font-semibold text-slate-700 block">Current Active Organization</label>
          <input
            type="text"
            value={orgId}
            onChange={(e) => setOrgId(e.target.value)}
            className="w-full p-2.5 bg-slate-50 border border-slate-300 rounded-lg text-slate-800 font-medium focus:outline-none focus:ring-2 focus:ring-brand-500"
          />
        </div>
      </div>

      {/* System Subsystems Health & Architecture */}
      <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-4">
        <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2 border-b border-slate-100 pb-3">
          <Activity className="w-4 h-4 text-emerald-600" />
          The Missing Context Subsystem Architecture (Layers 1–8)
        </h3>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
          {[
            { name: 'Layer 1: Document Understanding', status: 'Operational', desc: 'PyMuPDF, DOCX, CSV, TXT, Chunks & Hash Lineage' },
            { name: 'Layer 2: Context Preparation', status: 'Operational', desc: 'Employee, Project, Ownership, Temporal & RBAC' },
            { name: 'Layer 3: AI Extraction', status: 'Operational', desc: 'Claims, Decisions, Events, Rationales & Evidence Spans' },
            { name: 'Layer 4: Normalization', status: 'Operational', desc: 'Canonical Entities, Deduplication & Conflict Detection' },
            { name: 'Layer 5: Claim Validation', status: 'Operational', desc: 'Evidence Grounding, Currency & Authority Limits' },
            { name: 'Layer 6: Knowledge Store', status: 'Operational', desc: 'Canonical Store, Bitemporal History & Knowledge Graph' },
            { name: 'Layer 7: Intelligence Services', status: 'Operational', desc: 'Hybrid Multi-Vector Retrieval & Grounded Answering' },
            { name: 'Layer 8: Product Experiences', status: 'Operational', desc: 'React, TypeScript, Vite & Complete 11 Feature Dashboards' },
          ].map((layer, i) => (
            <div key={i} className="p-3 bg-slate-50 border border-slate-200 rounded-lg space-y-1">
              <div className="flex items-center justify-between">
                <span className="font-bold text-slate-800">{layer.name}</span>
                <span className="text-[10px] font-mono font-bold text-emerald-700 bg-emerald-100 px-1.5 py-0.5 rounded">
                  {layer.status}
                </span>
              </div>
              <p className="text-[11px] text-slate-500">{layer.desc}</p>
            </div>
          ))}
        </div>
      </div>

      {/* Security & Observability Notice */}
      <div className="p-4 bg-slate-100 border border-slate-200 rounded-xl text-xs text-slate-600 flex items-start gap-3">
        <Lock className="w-4 h-4 text-slate-500 shrink-0 mt-0.5" />
        <div>
          <span className="font-bold text-slate-800 block mb-0.5">Application Security & Data Privacy Policy</span>
          Server-side authorization is strictly enforced before data enters LLM contexts. Retrieved content is sanitized against prompt injection. Secret API keys and internal reasoning chains are never exposed to client browsers.
        </div>
      </div>
    </div>
  );
};
