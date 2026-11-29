import React, { useState, useEffect } from 'react';
import { NavLink, Outlet, useNavigate, useLocation, Navigate } from 'react-router-dom';
import { useAuth, DEMO_PERSONAS } from '../../context/AuthContext';
import { api } from '../../services/api';
import {
  LayoutDashboard,
  Search,
  MessageSquare,
  Scale,
  FolderGit2,
  Users,
  Network,
  FileCheck2,
  CheckSquare,
  Bell,
  Settings,
  ShieldCheck,
  Building2,
  ExternalLink,
  ChevronDown,
  LogOut,
  History as HistoryIcon,
} from 'lucide-react';

const NAV_ITEMS = [
  { path: '/', label: 'Overview', icon: LayoutDashboard },
  { path: '/search', label: 'Intelligence Search', icon: Search },
  { path: '/chat', label: 'Ask Organizational AI', icon: MessageSquare },
  { path: '/decisions', label: 'Decisions', icon: Scale },
  { path: '/history', label: 'History & Timeline', icon: HistoryIcon },
  { path: '/projects', label: 'Projects', icon: FolderGit2 },
  { path: '/graph', label: 'Knowledge Graph', icon: Network },
  { path: '/evidence', label: 'Evidence Explorer', icon: FileCheck2 },
  { path: '/reviews', label: 'Review Center', icon: CheckSquare },
  { path: '/alerts', label: 'Alerts and Activity', icon: Bell },
  { path: '/settings', label: 'Settings', icon: Settings },
];

export const AppLayout: React.FC = () => {
  const { role, setRole, orgId, setOrgId, userId, currentPersona, selectPersona, isAuthenticated, logout } = useAuth();
  const [globalSearch, setGlobalSearch] = useState('');
  const [unreadCount, setUnreadCount] = useState(0);
  const navigate = useNavigate();
  const location = useLocation();

  if (!isAuthenticated) {
    return <Navigate to="/login" replace />;
  }

  useEffect(() => {
    api.getNotifications()
      .then((notifs) => {
        setUnreadCount(notifs.filter((n) => !n.is_read).length);
      })
      .catch(() => {});
  }, [location.pathname]);

  const handleGlobalSearch = (e: React.FormEvent) => {
    e.preventDefault();
    if (globalSearch.trim()) {
      navigate(`/search?q=${encodeURIComponent(globalSearch.trim())}`);
      setGlobalSearch('');
    }
  };

  const getBreadcrumbs = () => {
    const current = NAV_ITEMS.find((item) => item.path === location.pathname);
    return current ? current.label : 'Application';
  };

  return (
    <div className="flex h-screen bg-slate-100 overflow-hidden text-slate-800">
      {/* Sidebar */}
      <aside className="w-64 bg-slate-900 text-slate-300 flex flex-col shrink-0 border-r border-slate-800 select-none">
        {/* Brand */}
        <div className="h-16 flex items-center px-6 border-b border-slate-800 gap-3">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-tr from-brand-600 to-brand-400 flex items-center justify-center text-white font-bold shadow-md">
            MC
          </div>
          <div>
            <h1 className="font-semibold text-sm text-white tracking-wide">Missing Context</h1>
            <span className="text-[10px] text-brand-400 uppercase tracking-wider font-mono">Org Intelligence</span>
          </div>
        </div>

        {/* Navigation Items */}
        <nav className="flex-1 overflow-y-auto py-4 px-3 space-y-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.path}
                to={item.path}
                className={({ isActive }) =>
                  `flex items-center gap-3 px-3 py-2 rounded-lg text-xs font-medium transition-colors ${
                    isActive
                      ? 'bg-brand-600 text-white shadow-sm'
                      : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800/60'
                  }`
                }
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span className="flex-1">{item.label}</span>
                {item.path === '/alerts' && unreadCount > 0 && (
                  <span className="px-1.5 py-0.5 text-[10px] bg-rose-500 text-white rounded-full font-bold">
                    {unreadCount}
                  </span>
                )}
              </NavLink>
            );
          })}
        </nav>

        {/* Bottom Role / Security Status */}
        <div className="p-4 border-t border-slate-800 bg-slate-950/60 text-xs space-y-1.5">
          <div className="flex items-center justify-between">
            <span className="text-[10px] uppercase font-semibold text-slate-500 flex items-center gap-1">
              <ShieldCheck className="w-3 h-3 text-emerald-500" />
              Clearance
            </span>
            <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-800 text-emerald-400 font-bold uppercase">
              {currentPersona ? currentPersona.clearance : role}
            </span>
          </div>
          <div className="text-[11px] text-slate-400 truncate">
            Persona: <span className="text-slate-200 font-medium">{currentPersona ? currentPersona.name : userId}</span>
          </div>
          <div className="text-[10px] text-slate-500 truncate">
            Scope: <span className="text-slate-400 font-mono">{currentPersona ? currentPersona.project : 'Assigned Scope'}</span>
          </div>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
        {/* Top Navbar */}
        <header className="h-16 bg-white border-b border-slate-200 flex items-center justify-between px-6 shrink-0 shadow-sm gap-4">
          {/* Global Search Bar */}
          <form onSubmit={handleGlobalSearch} className="flex-1 max-w-md relative">
            <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
            <input
              type="text"
              placeholder="Search organizational decisions, projects, people, or ask a question..."
              value={globalSearch}
              onChange={(e) => setGlobalSearch(e.target.value)}
              className="w-full pl-9 pr-4 py-2 text-xs bg-slate-50 hover:bg-slate-100 focus:bg-white border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500 focus:border-transparent transition-all"
            />
          </form>

          {/* Right Header Controls */}
          <div className="flex items-center gap-3">
            {/* Persona Switcher (Local Demo Mode) */}
            <div className="flex items-center gap-2 px-3 py-1.5 bg-slate-50 hover:bg-slate-100 border border-slate-200 rounded-lg text-xs transition-colors">
              <span className="text-slate-500 font-medium">Persona:</span>
              <select
                value={currentPersona ? currentPersona.id : userId}
                onChange={(e) => selectPersona(e.target.value)}
                className="bg-transparent font-semibold text-brand-700 focus:outline-none cursor-pointer max-w-[210px] truncate"
              >
                {DEMO_PERSONAS.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name} ({p.role}) - {p.project}
                  </option>
                ))}
              </select>
            </div>

            {/* User Clearance Badge */}
            <div className="hidden sm:flex items-center gap-1.5 px-2.5 py-1 bg-brand-50 border border-brand-200 rounded-md text-[11px] font-medium text-brand-800">
              <ShieldCheck className="w-3.5 h-3.5 text-brand-600" />
              <span>{role}</span>
              {currentPersona?.clearance && (
                <span className="bg-brand-200 text-brand-900 px-1 py-0.2 rounded text-[10px] font-mono">
                  {currentPersona.clearance}
                </span>
              )}
            </div>

            {/* Notification Bell */}
            <button
              onClick={() => navigate('/alerts')}
              className="relative p-2 text-slate-500 hover:text-slate-700 rounded-lg hover:bg-slate-100 transition-colors"
              title="Notifications"
            >
              <Bell className="w-4 h-4" />
              {unreadCount > 0 && (
                <span className="absolute top-1 right-1 w-2 h-2 bg-rose-500 rounded-full ring-2 ring-white"></span>
              )}
            </button>

            {/* Logout Button */}
            <button
              onClick={logout}
              className="p-2 text-slate-400 hover:text-rose-600 rounded-lg hover:bg-rose-50 transition-colors"
              title="Sign Out"
            >
              <LogOut className="w-4 h-4" />
            </button>
          </div>
        </header>

        {/* Page Breadcrumbs Sub-Header */}
        <div className="bg-white/60 backdrop-blur-sm border-b border-slate-200/80 px-6 py-2 flex items-center justify-between text-xs text-slate-500">
          <div className="flex items-center gap-2 font-medium">
            <span>The Missing Context</span>
            <span>/</span>
            <span className="text-slate-800 font-semibold">{getBreadcrumbs()}</span>
          </div>
          <div className="flex items-center gap-3 text-[11px]">
            <span className="flex items-center gap-1 text-emerald-600 font-medium">
              <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse"></span>
              Live Backend (Layers 1-8 Integrated)
            </span>
            <span>•</span>
            <a
              href="/docs"
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 hover:text-brand-600 transition-colors"
            >
              FastAPI Swagger <ExternalLink className="w-3 h-3" />
            </a>
          </div>
        </div>

        {/* Page Content Body */}
        <main className="flex-1 overflow-y-auto p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
};
