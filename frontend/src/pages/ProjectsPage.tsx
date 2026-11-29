import React, { useState, useEffect } from 'react';
import { useSearchParams } from 'react-router-dom';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { ProjectIntelligenceDTO } from '../types';
import { LoadingState } from '../components/common/LoadingState';
import { EmptyState } from '../components/common/EmptyState';
import {
  FolderGit2,
  Calendar,
  AlertTriangle,
  Scale,
  ShieldAlert,
  Clock,
  History,
  FileText,
  Upload,
  Plus,
  CheckCircle2,
  Lock,
  RefreshCw,
  FileCheck,
  Layers,
  User,
  Building,
  AlertCircle,
  X,
  FileUp,
  Search,
  ExternalLink,
} from 'lucide-react';

interface ProjectItem {
  id: string;
  project_code: string;
  name: string;
  canonical_name?: string;
  description?: string;
  status?: string;
  department?: string;
  lead_name?: string;
  resource_count?: number;
  decision_count?: number;
}

interface ProjectDocItem {
  id: string;
  source_id: string;
  title: string;
  file_name: string;
  file_format: string;
  file_size_bytes: number;
  classification: string;
  processing_status: string;
  version_number?: number;
  chunk_count: number;
  created_at?: string;
  has_access?: boolean;
}

export const ProjectsPage: React.FC = () => {
  const { role, currentPersona } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();
  const selectedCodeParam = searchParams.get('id');

  const [projects, setProjects] = useState<ProjectItem[]>([]);
  const [selectedProject, setSelectedProject] = useState<ProjectItem | null>(null);
  const [projectIntel, setProjectIntel] = useState<any | null>(null);
  const [projectDecisions, setProjectDecisions] = useState<any[]>([]);
  const [projectDocs, setProjectDocs] = useState<ProjectDocItem[]>([]);

  const [searchQuery, setSearchQuery] = useState('');
  const [loadingProjects, setLoadingProjects] = useState(true);
  const [loadingDetails, setLoadingDetails] = useState(false);
  const [loadingDocs, setLoadingDocs] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [accessDenied, setAccessDenied] = useState(false);

  // Tab selection: 'overview' | 'resources' | 'decisions'
  const [activeTab, setActiveTab] = useState<'overview' | 'resources' | 'decisions'>('overview');

  // Temporal comparison state
  const [compareDate, setCompareDate] = useState<string>('');
  const [historicalState, setHistoricalState] = useState<any | null>(null);
  const [comparing, setComparing] = useState(false);

  // Upload modal state
  const [showUploadModal, setShowUploadModal] = useState(false);
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploadTitle, setUploadTitle] = useState('');
  const [uploadSourceId, setUploadSourceId] = useState('');
  const [uploadClassification, setUploadClassification] = useState('INTERNAL');
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadSuccess, setUploadSuccess] = useState<string | null>(null);

  // Create Project modal state
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [newProjectName, setNewProjectName] = useState('');
  const [newProjectCode, setNewProjectCode] = useState('');
  const [newProjectDesc, setNewProjectDesc] = useState('');
  const [newProjectDept, setNewProjectDept] = useState('Engineering');
  const [creatingProject, setCreatingProject] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);

  const canUpload = role === 'ADMIN' || role === 'SYSTEM_ADMIN' || role === 'TECH_LEAD' || role === 'PRODUCT_MANAGER';
  const isAdmin = role === 'ADMIN' || role === 'SYSTEM_ADMIN' || role === 'SECURITY_ADMIN';

  // Load project list
  useEffect(() => {
    loadProjectsList();
  }, [role]);

  const loadProjectsList = async () => {
    setLoadingProjects(true);
    setError(null);
    try {
      const res = await api.getProjects();
      const rawItems: any[] = Array.isArray(res) ? res : (res?.items || []);
      const items: ProjectItem[] = rawItems.map((p: any) => ({
        ...p,
        name: p.canonical_name || p.name || p.project_code,
        canonical_name: p.canonical_name || p.name || p.project_code,
      }));
      setProjects(items);

      if (items.length > 0) {
        // Select matching project from URL param or default to first
        const match = items.find(
          (p) =>
            p.project_code.toLowerCase() === (selectedCodeParam || '').toLowerCase() ||
            p.id.toLowerCase() === (selectedCodeParam || '').toLowerCase()
        );
        const target = match || items[0];
        setSelectedProject(target);
        setSearchParams({ id: target.project_code }, { replace: true });
      } else {
        setSelectedProject(null);
      }
    } catch (err: any) {
      setError(err.message || 'Failed to load projects');
    } finally {
      setLoadingProjects(false);
    }
  };

  // When selectedProject changes, load details and documents
  useEffect(() => {
    if (selectedProject) {
      loadProjectData(selectedProject);
    }
  }, [selectedProject?.id]);

  const loadProjectData = async (proj: ProjectItem) => {
    setLoadingDetails(true);
    setLoadingDocs(true);
    setError(null);
    setAccessDenied(false);
    setHistoricalState(null);

    // 1. Load project intelligence
    try {
      const intel = await api.getProjectIntelligence(proj.project_code || proj.id);
      setProjectIntel(intel);
    } catch (err: any) {
      if (
        err.message &&
        (err.message.includes('403') ||
          err.message.toLowerCase().includes('authorized') ||
          err.message.toLowerCase().includes('forbidden'))
      ) {
        setAccessDenied(true);
      }
      setProjectIntel(null);
    } finally {
      setLoadingDetails(false);
    }

    // 1.5 Load canonical project decisions
    try {
      const decs = await api.getProjectDecisions(proj.id);
      setProjectDecisions(Array.isArray(decs) ? decs : []);
    } catch (err: any) {
      setProjectDecisions([]);
    }

    // 2. Load project documents
    try {
      const docsRes = await api.getProjectDocuments(proj.id);
      const rawDocs = docsRes.documents || (Array.isArray(docsRes) ? docsRes : []);
      const mappedDocs: ProjectDocItem[] = rawDocs.map((d: any) => ({
        id: d.id,
        source_id: d.source_id || d.id,
        title: d.title || d.original_filename || 'Untitled Resource',
        file_name: d.file_name || d.original_filename || 'resource',
        file_format: d.file_format || d.source_type || 'PDF',
        file_size_bytes: d.file_size_bytes || d.file_size || 0,
        classification: d.classification || 'INTERNAL',
        processing_status: d.processing_status || 'PARSED',
        chunk_count: d.chunk_count || (d.chunks ? d.chunks.length : 0),
        version_number: d.version_number || 1,
        created_at: d.created_at,
        has_access: d.has_access !== false,
      }));
      setProjectDocs(mappedDocs);
    } catch (err: any) {
      setProjectDocs([]);
    } finally {
      setLoadingDocs(false);
    }
  };

  const handleSelectProject = (proj: ProjectItem) => {
    setSelectedProject(proj);
    setSearchParams({ id: proj.project_code });
  };

  const handleHistoricalComparison = async () => {
    if (!compareDate || !selectedProject) return;
    setComparing(true);
    try {
      const hist = await api.executeIntelligenceQuery(
        `What was the status and decisions for ${selectedProject.name} as of ${compareDate}?`,
        selectedProject.project_code,
        compareDate
      );
      setHistoricalState(hist);
    } catch (err: any) {
      alert(`Point-in-time slice failed: ${err.message}`);
    } finally {
      setComparing(false);
    }
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      // 25MB client check
      if (file.size > 25 * 1024 * 1024) {
        setUploadError('File size exceeds the 25 MB limit.');
        setUploadFile(null);
        return;
      }
      setUploadFile(file);
      setUploadError(null);
      if (!uploadTitle) {
        setUploadTitle(file.name.replace(/\.[^/.]+$/, '').replace(/[-_]/g, ' '));
      }
      if (!uploadSourceId) {
        setUploadSourceId(`DOC-${Date.now().toString(36).toUpperCase()}`);
      }
    }
  };

  const handleUploadSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!uploadFile || !selectedProject) {
      setUploadError('Please select a file to upload.');
      return;
    }
    setUploading(true);
    setUploadError(null);
    setUploadSuccess(null);

    const formData = new FormData();
    formData.append('file', uploadFile);
    formData.append('source_id', uploadSourceId.trim() || `DOC-${Date.now()}`);
    formData.append('title', uploadTitle.trim() || uploadFile.name);
    formData.append('project_id', selectedProject.id);
    formData.append('classification', uploadClassification);

    try {
      const result = await api.uploadProjectResource(formData);
      setUploadSuccess(`Resource successfully ingested and indexed (${result.chunk_count || 1} chunks created).`);
      // Reload documents and intelligence live
      await loadProjectData(selectedProject);
      await loadProjectsList();
      setTimeout(() => {
        setShowUploadModal(false);
        setUploadFile(null);
        setUploadTitle('');
        setUploadSourceId('');
        setUploadSuccess(null);
      }, 1200);
    } catch (err: any) {
      setUploadError(err.message || 'Resource upload failed. Verify permissions and file format.');
    } finally {
      setUploading(false);
    }
  };

  const handleCreateProject = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newProjectName.trim() || !newProjectCode.trim()) {
      setCreateError('Project name and code are required.');
      return;
    }
    setCreatingProject(true);
    setCreateError(null);

    try {
      const created = await api.createProject({
        name: newProjectName.trim(),
        canonical_name: newProjectName.trim(),
        project_code: newProjectCode.trim().toUpperCase(),
        description: newProjectDesc.trim(),
        department: newProjectDept,
      });
      setShowCreateModal(false);
      setNewProjectName('');
      setNewProjectCode('');
      setNewProjectDesc('');
      await loadProjectsList();
      if (created) {
        const item: ProjectItem = {
          ...created,
          name: created.canonical_name || created.name || created.project_code,
          canonical_name: created.canonical_name || created.name || created.project_code,
        };
        setSelectedProject(item);
        setSearchParams({ id: item.project_code });
      }
    } catch (err: any) {
      setCreateError(err.message || 'Failed to create project.');
    } finally {
      setCreatingProject(false);
    }
  };

  const formatFileSize = (bytes: number) => {
    if (!bytes || bytes === 0) return '0 B';
    const k = 1024;
    const sizes = ['B', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(1)) + ' ' + sizes[i];
  };

  const getClassificationBadge = (classification: string) => {
    switch ((classification || '').toUpperCase()) {
      case 'RESTRICTED':
        return 'bg-rose-100 text-rose-800 border-rose-300';
      case 'CONFIDENTIAL':
        return 'bg-amber-100 text-amber-800 border-amber-300';
      case 'INTERNAL':
        return 'bg-emerald-100 text-emerald-800 border-emerald-300';
      case 'PUBLIC':
      default:
        return 'bg-blue-100 text-blue-800 border-blue-300';
    }
  };

  const getProcessingStatusBadge = (status: string) => {
    const s = (status || '').toUpperCase();
    if (s === 'COMPLETED' || s === 'INDEXED' || s === 'PARSED') {
      return (
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
          <CheckCircle2 className="w-3 h-3 text-emerald-500" />
          {s === 'COMPLETED' ? 'Indexed' : s === 'PARSED' ? 'Parsed' : s}
        </span>
      );
    }
    if (s === 'OCR_REQUIRED' || s === 'PARTIAL') {
      return (
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-semibold bg-amber-50 text-amber-700 border border-amber-200">
          <AlertTriangle className="w-3 h-3 text-amber-500" />
          {s === 'OCR_REQUIRED' ? 'OCR Required' : 'Partial'}
        </span>
      );
    }
    if (s === 'FAILED') {
      return (
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-semibold bg-rose-50 text-rose-700 border border-rose-200">
          <AlertCircle className="w-3 h-3 text-rose-500" />
          Failed
        </span>
      );
    }
    return (
      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-semibold bg-blue-50 text-blue-700 border border-blue-200">
        <RefreshCw className="w-3 h-3 text-blue-500 animate-spin" />
        Processing
      </span>
    );
  };

  const filteredProjects = projects.filter((p) => {
    if (!searchQuery.trim()) return true;
    const q = searchQuery.toLowerCase();
    return (
      p.name?.toLowerCase().includes(q) ||
      p.project_code?.toLowerCase().includes(q) ||
      p.department?.toLowerCase().includes(q) ||
      p.lead_name?.toLowerCase().includes(q) ||
      p.description?.toLowerCase().includes(q)
    );
  });

  return (
    <div className="space-y-6 max-w-7xl mx-auto pb-12">
      {/* Header with Title and Actions */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900 tracking-tight flex items-center gap-2">
            <FolderGit2 className="w-5 h-5 text-brand-600" />
            Project Intelligence & Resources
          </h2>
          <p className="text-xs text-slate-500 mt-1">
            Grounded project profiles, milestones, decisions, documented risks, and verified project resource repositories.
          </p>
        </div>

        <div className="flex items-center gap-3">
          {/* Create Project Button (Admin Only) */}
          {isAdmin && (
            <button
              onClick={() => setShowCreateModal(true)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-slate-900 hover:bg-slate-800 text-white rounded-lg text-xs font-semibold shadow-sm transition-colors"
            >
              <Plus className="w-3.5 h-3.5" />
              New Project
            </button>
          )}

          {/* Upload Resource Button */}
          {canUpload && selectedProject && (
            <button
              onClick={() => {
                setShowUploadModal(true);
                setUploadError(null);
                setUploadSuccess(null);
              }}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-brand-600 hover:bg-brand-700 text-white rounded-lg text-xs font-semibold shadow-sm transition-colors"
            >
              <Upload className="w-3.5 h-3.5" />
              Upload Resource
            </button>
          )}

          {/* Refresh Button */}
          <button
            onClick={() => {
              loadProjectsList();
              if (selectedProject) loadProjectData(selectedProject);
            }}
            className="p-1.5 border border-slate-200 hover:bg-slate-50 rounded-lg text-slate-600 transition-colors"
            title="Refresh projects"
          >
            <RefreshCw className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* SEARCHABLE PROJECT HUB / SELECTOR GRID */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="relative flex-1 min-w-[240px] max-w-md">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
            <input
              type="text"
              placeholder="Search projects by name, code, department, lead..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full pl-9 pr-3 py-1.5 bg-slate-50 border border-slate-200 rounded-lg text-xs text-slate-700 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-brand-500 focus:bg-white transition-all"
            />
            {searchQuery && (
              <button
                onClick={() => setSearchQuery('')}
                className="absolute right-2.5 top-2 text-slate-400 hover:text-slate-600"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>

          <div className="flex items-center gap-2">
            <span className="text-xs text-slate-500 font-medium">Quick switch:</span>
            <select
              value={selectedProject?.project_code || ''}
              onChange={(e) => {
                const target = projects.find((p) => p.project_code === e.target.value);
                if (target) handleSelectProject(target);
              }}
              className="px-3 py-1.5 bg-slate-50 border border-slate-200 rounded-lg text-xs font-semibold text-slate-800 focus:outline-none focus:ring-2 focus:ring-brand-500 shadow-sm min-w-[180px]"
            >
              {projects.map((p) => (
                <option key={p.id} value={p.project_code}>
                  {p.project_code} — {p.name}
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* Project Cards Grid */}
        {loadingProjects ? (
          <div className="py-6">
            <LoadingState message="Loading projects from organizational knowledge store..." />
          </div>
        ) : projects.length === 0 ? (
          <div className="p-8 text-center space-y-3">
            <FolderGit2 className="w-10 h-10 text-slate-300 mx-auto" />
            <h4 className="text-sm font-bold text-slate-800">
              {isAdmin ? 'No Projects Found in Organization' : 'No Accessible Projects'}
            </h4>
            <p className="text-xs text-slate-500 max-w-md mx-auto">
              {isAdmin
                ? 'No projects have been registered for this organization yet. As an administrator, you can initialize the first project repository.'
                : 'You do not have active memberships or explicit access grants for any project in this organization. Contact your organization administrator or project lead to be added to a project.'}
            </p>
            {isAdmin && (
              <button
                onClick={() => setShowCreateModal(true)}
                className="inline-flex items-center gap-1.5 px-4 py-2 bg-brand-600 hover:bg-brand-700 text-white text-xs font-semibold rounded-lg shadow-sm transition-colors"
              >
                <Plus className="w-4 h-4" />
                Create First Project
              </button>
            )}
          </div>
        ) : filteredProjects.length === 0 ? (
          <div className="py-6 text-center text-xs text-slate-500">
            No projects match <span className="font-semibold text-slate-700">"{searchQuery}"</span>.
            <button onClick={() => setSearchQuery('')} className="ml-2 text-brand-600 hover:underline">
              Clear search
            </button>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-3 pt-1">
            {filteredProjects.map((p) => {
              const isSelected = selectedProject?.id === p.id || selectedProject?.project_code === p.project_code;
              return (
                <div
                  key={p.id}
                  onClick={() => handleSelectProject(p)}
                  className={`p-3 rounded-lg border text-left cursor-pointer transition-all ${
                    isSelected
                      ? 'border-brand-500 bg-brand-50/40 shadow-sm ring-1 ring-brand-500'
                      : 'border-slate-200 bg-slate-50/50 hover:bg-white hover:border-slate-300'
                  }`}
                >
                  <div className="flex items-center justify-between gap-1 mb-1.5">
                    <span className="text-[10px] font-mono font-bold px-1.5 py-0.5 rounded bg-white border border-slate-200 text-brand-700">
                      {p.project_code}
                    </span>
                    <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200">
                      {p.status || 'ACTIVE'}
                    </span>
                  </div>
                  <h4 className="text-xs font-bold text-slate-900 truncate" title={p.name}>
                    {p.name}
                  </h4>
                  {p.department && (
                    <span className="text-[10px] text-slate-400 block truncate mt-0.5">{p.department}</span>
                  )}
                  <div className="flex items-center justify-between text-[10px] text-slate-500 mt-2 pt-2 border-t border-slate-100">
                    <span className="truncate max-w-[100px]">{p.lead_name || 'Unassigned'}</span>
                    <div className="flex items-center gap-2 text-slate-400 font-mono">
                      <span>{p.resource_count ?? 0} docs</span>
                      <span>•</span>
                      <span>{p.decision_count ?? 0} decs</span>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {error && (
        <div className="p-4 bg-rose-50 border border-rose-200 rounded-xl text-xs text-rose-800 flex items-center gap-2">
          <AlertCircle className="w-4 h-4 text-rose-600 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* SELECTED PROJECT DETAIL VIEW */}
      {selectedProject && (
        <div className="space-y-6">
          {/* Project Profile Header Banner */}
          <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm">
            <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-100 pb-4">
              <div>
                <div className="flex items-center gap-2 mb-1">
                  <span className="text-xs font-mono font-bold px-2 py-0.5 rounded bg-brand-50 text-brand-700 border border-brand-200">
                    {selectedProject.project_code}
                  </span>
                  <span className="text-xs font-semibold px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200">
                    {selectedProject.status || 'ACTIVE'}
                  </span>
                  {selectedProject.department && (
                    <span className="text-xs text-slate-500 flex items-center gap-1">
                      <Building className="w-3 h-3 text-slate-400" />
                      {selectedProject.department}
                    </span>
                  )}
                </div>
                <h3 className="text-xl font-bold text-slate-900">{selectedProject.name}</h3>
                {selectedProject.description && (
                  <p className="text-xs text-slate-600 mt-1 max-w-3xl">{selectedProject.description}</p>
                )}
              </div>

              {/* Verified Ownership & Stats */}
              <div className="flex items-center gap-6 text-right">
                <div>
                  <span className="text-[10px] text-slate-400 uppercase tracking-wider block">Lead / Owner</span>
                  <span className="text-xs font-bold text-slate-800 flex items-center gap-1 justify-end">
                    <User className="w-3 h-3 text-slate-400" />
                    {selectedProject.lead_name || projectIntel?.lead_names?.[0] || 'Unassigned'}
                  </span>
                </div>
                <div className="border-l border-slate-200 pl-4">
                  <span className="text-[10px] text-slate-400 uppercase tracking-wider block">Resources</span>
                  <span className="text-xs font-bold text-slate-800">{projectDocs.length}</span>
                </div>
                <div className="border-l border-slate-200 pl-4">
                  <span className="text-[10px] text-slate-400 uppercase tracking-wider block">Decisions</span>
                  <span className="text-xs font-bold text-slate-800">
                    {projectDecisions.length || projectIntel?.active_decisions?.length || selectedProject.decision_count || 0}
                  </span>
                </div>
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

              <div className="flex items-center gap-2">
                <button
                  onClick={() => setActiveTab('overview')}
                  className={`px-3 py-1 rounded-md text-xs font-medium transition-colors ${
                    activeTab === 'overview'
                      ? 'bg-brand-50 text-brand-700 font-semibold'
                      : 'text-slate-600 hover:bg-slate-100'
                  }`}
                >
                  Overview & Intelligence
                </button>
                <button
                  onClick={() => setActiveTab('resources')}
                  className={`px-3 py-1 rounded-md text-xs font-medium transition-colors flex items-center gap-1 ${
                    activeTab === 'resources'
                      ? 'bg-brand-50 text-brand-700 font-semibold'
                      : 'text-slate-600 hover:bg-slate-100'
                  }`}
                >
                  Resources ({projectDocs.length})
                </button>
                <button
                  onClick={() => setActiveTab('decisions')}
                  className={`px-3 py-1 rounded-md text-xs font-medium transition-colors ${
                    activeTab === 'decisions'
                      ? 'bg-brand-50 text-brand-700 font-semibold'
                      : 'text-slate-600 hover:bg-slate-100'
                  }`}
                >
                  Decisions ({projectDecisions.length || projectIntel?.active_decisions?.length || 0})
                </button>
              </div>
            </div>

            {/* Historical comparison result box */}
            {historicalState && (
              <div className="mt-4 p-4 bg-purple-50 border border-purple-200 rounded-xl text-xs space-y-2">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-purple-900">Historical Snapshot as of {compareDate}</span>
                  <button onClick={() => setHistoricalState(null)} className="text-purple-600 hover:underline">
                    Dismiss
                  </button>
                </div>
                <p className="text-purple-800 leading-relaxed">{historicalState.answer}</p>
              </div>
            )}
          </div>

          {/* Access Denied Warning */}
          {accessDenied && (
            <div className="p-5 bg-amber-50 border border-amber-200 rounded-xl flex items-start gap-3">
              <ShieldAlert className="w-5 h-5 text-amber-600 shrink-0 mt-0.5" />
              <div>
                <h4 className="text-xs font-bold text-amber-900">Restricted Project Context</h4>
                <p className="text-xs text-amber-800 mt-0.5">
                  Your identity ({currentPersona?.name || role}) does not have an active membership grant for{' '}
                  <strong>{selectedProject.name}</strong>. In accordance with organizational security policy, deep
                  intelligence and decision graphs are withheld.
                </p>
              </div>
            </div>
          )}

          {/* TAB 1: OVERVIEW & INTELLIGENCE */}
          {activeTab === 'overview' && (
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              {/* 1. Project Milestones & Events */}
              <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
                <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-2">
                  <Calendar className="w-4 h-4 text-blue-600" />
                  Documented Milestones & Events
                </h4>

                {!projectIntel || !projectIntel.milestones || projectIntel.milestones.length === 0 ? (
                  <p className="text-xs text-slate-400 italic py-4">No milestone records tracked in knowledge store.</p>
                ) : (
                  <div className="space-y-2">
                    {projectIntel.milestones.map((m: any, i: number) => (
                      <div key={i} className="p-3 bg-slate-50 border border-slate-200 rounded-lg text-xs">
                        <span className="font-bold text-slate-800 block">{m.title || m.event_type}</span>
                        <span className="text-[10px] text-slate-400 block mt-0.5">
                          {m.start_time || 'Recorded milestone'}
                        </span>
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

                {(() => {
                  const displayDecisions = projectDecisions.length > 0
                    ? projectDecisions
                    : (projectIntel?.active_decisions || []);

                  if (displayDecisions.length === 0) {
                    return <p className="text-xs text-slate-400 italic py-4">No decisions recorded for this project.</p>;
                  }

                  return (
                    <div className="space-y-2">
                      {displayDecisions.map((dec: any, i: number) => {
                        const status = dec.lifecycle_status || dec.decision_status || 'PROPOSED';
                        const maker = dec.decision_maker || dec.approver_name || dec.approver_id || 'Authorized Lead';
                        const evidenceCount = dec.evidence_count ?? (dec.supporting_evidence_ids?.length || (dec.source_document_id ? 1 : 0));
                        return (
                          <div key={dec.id || i} className="p-3 bg-slate-50 border border-slate-200 rounded-lg text-xs">
                            <span className="font-bold text-slate-800 block truncate">{dec.title}</span>
                            <div className="flex items-center justify-between mt-1 text-[10px] text-slate-400">
                              <span>
                                Status: <strong className="text-slate-600">{status}</strong>
                              </span>
                              <span>{evidenceCount} quote(s)</span>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  );
                })()}
              </div>

              {/* 3. Documented Risks */}
              <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
                <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-2">
                  <AlertTriangle className="w-4 h-4 text-amber-600" />
                  Documented Risks
                </h4>

                {!projectIntel || !projectIntel.flagged_risks || projectIntel.flagged_risks.length === 0 ? (
                  <div className="p-4 bg-emerald-50 border border-emerald-200 rounded-lg text-xs text-emerald-800">
                    Zero active risks documented in project evidence.
                  </div>
                ) : (
                  <div className="space-y-2">
                    {projectIntel.flagged_risks.map((r: any, i: number) => (
                      <div key={i} className="p-3 bg-amber-50/60 border border-amber-200 rounded-lg text-xs text-amber-900">
                        <span className="font-semibold block">{r.risk_text || r.title || JSON.stringify(r)}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}

          {/* TAB 2: RESOURCES & DOCUMENTS */}
          {activeTab === 'resources' && (
            <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
              <div className="p-5 border-b border-slate-200 flex flex-wrap items-center justify-between gap-4">
                <div>
                  <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-2">
                    <FileText className="w-4 h-4 text-brand-600" />
                    Project Documents and Source Records ({projectDocs.length})
                  </h4>
                  <p className="text-xs text-slate-500 mt-0.5">
                    Authorized project source records, design specifications, requirements, and policy-governed files.
                  </p>
                </div>
                {canUpload && (
                  <button
                    onClick={() => {
                      setShowUploadModal(true);
                      setUploadError(null);
                      setUploadSuccess(null);
                    }}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-brand-600 hover:bg-brand-700 text-white rounded-lg text-xs font-semibold shadow-sm transition-colors"
                  >
                    <Upload className="w-3.5 h-3.5" />
                    Upload Resource
                  </button>
                )}
              </div>

              {loadingDocs ? (
                <div className="p-8">
                  <LoadingState message="Loading project resources..." />
                </div>
              ) : projectDocs.length === 0 ? (
                <div className="p-8 text-center space-y-3">
                  <FileText className="w-10 h-10 text-slate-300 mx-auto" />
                  <h5 className="text-sm font-semibold text-slate-800">No Resources Ingested Yet</h5>
                  <p className="text-xs text-slate-500 max-w-md mx-auto">
                    This project does not have any attached documents or design records. Authorized project leads and
                    administrators can upload project resources above.
                  </p>
                  {canUpload && (
                    <button
                      onClick={() => setShowUploadModal(true)}
                      className="inline-flex items-center gap-1.5 px-4 py-2 bg-brand-600 text-white text-xs font-semibold rounded-lg hover:bg-brand-700 shadow-sm transition-colors"
                    >
                      <Upload className="w-4 h-4" />
                      Upload First Resource
                    </button>
                  )}
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs text-slate-600">
                    <thead className="bg-slate-50 text-slate-500 font-semibold border-b border-slate-200 text-[11px] uppercase tracking-wider">
                      <tr>
                        <th className="py-3 px-4">Title & Source</th>
                        <th className="py-3 px-4">Classification</th>
                        <th className="py-3 px-4">Format</th>
                        <th className="py-3 px-4">Size</th>
                        <th className="py-3 px-4">Processing Status</th>
                        <th className="py-3 px-4">Chunks</th>
                        <th className="py-3 px-4">Uploaded Date</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {projectDocs.map((doc) => (
                        <tr key={doc.id} className="hover:bg-slate-50/80 transition-colors">
                          <td className="py-3 px-4">
                            <span className="font-bold text-slate-900 block">{doc.title}</span>
                            <span className="text-[11px] text-slate-400 font-mono flex items-center gap-1 mt-0.5">
                              {doc.file_name} • ID: {doc.source_id} {doc.version_number ? `• v${doc.version_number}` : ''}
                            </span>
                          </td>
                          <td className="py-3 px-4">
                            <span
                              className={`px-2 py-0.5 rounded text-[10px] font-bold border ${getClassificationBadge(
                                doc.classification
                              )}`}
                            >
                              {doc.classification}
                            </span>
                          </td>
                          <td className="py-3 px-4 uppercase font-mono text-[11px] font-semibold text-slate-700">
                            {doc.file_format}
                          </td>
                          <td className="py-3 px-4 font-mono text-slate-500">{formatFileSize(doc.file_size_bytes)}</td>
                          <td className="py-3 px-4">
                            {getProcessingStatusBadge(doc.processing_status)}
                          </td>
                          <td className="py-3 px-4 font-bold text-slate-700">{doc.chunk_count}</td>
                          <td className="py-3 px-4 text-slate-400 text-[11px]">
                            {doc.created_at ? new Date(doc.created_at).toLocaleDateString() : 'Active'}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}

          {/* TAB 3: DECISIONS */}
          {activeTab === 'decisions' && (
            <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-4">
              <div className="flex items-center justify-between border-b border-slate-100 pb-3">
                <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-2">
                  <Scale className="w-4 h-4 text-purple-600" />
                  Decisions & Architectural Context ({projectDecisions.length || projectIntel?.active_decisions?.length || 0})
                </h4>
              </div>

              {(() => {
                const displayDecisions = projectDecisions.length > 0
                  ? projectDecisions
                  : (projectIntel?.active_decisions || []);

                if (displayDecisions.length === 0) {
                  return (
                    <p className="text-xs text-slate-400 italic py-6 text-center">
                      No decision records found for this project.
                    </p>
                  );
                }

                return (
                  <div className="space-y-3">
                    {displayDecisions.map((dec: any, i: number) => {
                      const status = dec.lifecycle_status || dec.decision_status || 'PROPOSED';
                      const statement = dec.statement || dec.canonical_decision_text || dec.title;
                      const maker = dec.decision_maker || dec.approver_name || dec.approver_id || 'Authorized Lead';
                      const authority = dec.authority_status || 'AUTHORIZED_APPROVER';
                      const evidenceCount = dec.evidence_count ?? (dec.supporting_evidence_ids?.length || (dec.source_document_id ? 1 : 0));

                      return (
                        <div key={dec.id || i} className="p-4 bg-slate-50 border border-slate-200 rounded-xl text-xs space-y-2">
                          <div className="flex items-center justify-between">
                            <span className="font-bold text-slate-900 text-sm">{dec.title}</span>
                            <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                              status === 'APPROVED' ? 'bg-emerald-100 text-emerald-800' :
                              status === 'REVOKED' ? 'bg-rose-100 text-rose-800' :
                              'bg-purple-100 text-purple-800'
                            }`}>
                              {status}
                            </span>
                          </div>
                          {statement && <p className="text-slate-600 leading-relaxed">{statement}</p>}
                          <div className="flex flex-wrap items-center gap-4 text-[11px] text-slate-400 pt-1 border-t border-slate-100 mt-2">
                            <span>Approver: <strong className="text-slate-600">{maker}</strong></span>
                            <span>•</span>
                            <span>Authority: <strong className="text-slate-600">{authority}</strong></span>
                            <span>•</span>
                            <span>Evidence: <strong className="text-slate-600">{evidenceCount} source citation(s)</strong></span>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                );
              })()}
            </div>
          )}
        </div>
      )}

      {/* ADMIN / LEAD UPLOAD RESOURCE MODAL */}
      {showUploadModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl shadow-2xl max-w-md w-full border border-slate-200 overflow-hidden">
            <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between bg-slate-50">
              <div className="flex items-center gap-2">
                <FileUp className="w-5 h-5 text-brand-600" />
                <h3 className="font-bold text-slate-800 text-sm">Upload Project Resource</h3>
              </div>
              <button
                onClick={() => setShowUploadModal(false)}
                className="text-slate-400 hover:text-slate-600 p-1 rounded-md"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <form onSubmit={handleUploadSubmit} className="p-6 space-y-4">
              {uploadError && (
                <div className="p-3 bg-rose-50 border border-rose-200 rounded-lg text-rose-800 text-xs flex items-start gap-2">
                  <AlertCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                  <span>{uploadError}</span>
                </div>
              )}

              {uploadSuccess && (
                <div className="p-3 bg-emerald-50 border border-emerald-200 rounded-lg text-emerald-800 text-xs flex items-start gap-2">
                  <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                  <span>{uploadSuccess}</span>
                </div>
              )}

              {/* Target Project Display */}
              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1">Target Project</label>
                <div className="px-3 py-2 bg-slate-100 rounded-lg text-xs font-medium text-slate-700">
                  {selectedProject?.project_code} — {selectedProject?.name}
                </div>
              </div>

              {/* File Selector */}
              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1">
                  File Document <span className="text-rose-500">*</span>
                </label>
                <input
                  type="file"
                  accept=".pdf,.docx,.txt,.json,.csv,.md"
                  onChange={handleFileChange}
                  className="w-full text-xs text-slate-500 file:mr-3 file:py-1.5 file:px-3 file:rounded-lg file:border-0 file:text-xs file:font-semibold file:bg-brand-50 file:text-brand-700 hover:file:bg-brand-100 cursor-pointer border border-slate-300 rounded-lg"
                  required
                />
                <span className="text-[10px] text-slate-400 mt-1 block">
                  Supported formats: PDF, DOCX, TXT, JSON, CSV, MD (Max 25 MB)
                </span>
              </div>

              {/* Title */}
              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1">
                  Document Title <span className="text-rose-500">*</span>
                </label>
                <input
                  type="text"
                  placeholder="e.g. Phoenix Architectural Design Doc 2026"
                  value={uploadTitle}
                  onChange={(e) => setUploadTitle(e.target.value)}
                  className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500"
                  required
                />
              </div>

              {/* Source ID */}
              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1">Source Identifier</label>
                <input
                  type="text"
                  placeholder="e.g. DOC-PHX-ARCH-01"
                  value={uploadSourceId}
                  onChange={(e) => setUploadSourceId(e.target.value)}
                  className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg font-mono focus:outline-none focus:ring-2 focus:ring-brand-500"
                />
              </div>

              {/* Classification */}
              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1">Data Classification</label>
                <select
                  value={uploadClassification}
                  onChange={(e) => setUploadClassification(e.target.value)}
                  className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500"
                >
                  <option value="PUBLIC">PUBLIC — Open to all organizational viewers</option>
                  <option value="INTERNAL">INTERNAL — Standard employee & project context</option>
                  <option value="CONFIDENTIAL">CONFIDENTIAL — Restricted to verified members & leads</option>
                  <option value="RESTRICTED">RESTRICTED — Strict security & admin clearance only</option>
                </select>
              </div>

              {/* Actions */}
              <div className="pt-2 flex items-center justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setShowUploadModal(false)}
                  className="px-3 py-2 text-xs text-slate-600 hover:bg-slate-100 rounded-lg font-medium transition-colors"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={uploading || !uploadFile}
                  className="px-4 py-2 bg-brand-600 hover:bg-brand-700 disabled:bg-slate-300 text-white text-xs font-semibold rounded-lg shadow-sm transition-colors flex items-center gap-1.5"
                >
                  {uploading ? (
                    <>
                      <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                      Ingesting & Chunking...
                    </>
                  ) : (
                    <>
                      <Upload className="w-3.5 h-3.5" />
                      Ingest Resource
                    </>
                  )}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ADMIN CREATE PROJECT MODAL */}
      {showCreateModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl shadow-2xl max-w-md w-full border border-slate-200 overflow-hidden">
            <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between bg-slate-50">
              <div className="flex items-center gap-2">
                <Plus className="w-5 h-5 text-brand-600" />
                <h3 className="font-bold text-slate-800 text-sm">Create New Project</h3>
              </div>
              <button
                onClick={() => setShowCreateModal(false)}
                className="text-slate-400 hover:text-slate-600 p-1 rounded-md"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <form onSubmit={handleCreateProject} className="p-6 space-y-4">
              {createError && (
                <div className="p-3 bg-rose-50 border border-rose-200 rounded-lg text-rose-800 text-xs flex items-start gap-2">
                  <AlertCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                  <span>{createError}</span>
                </div>
              )}

              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1">
                  Project Code <span className="text-rose-500">*</span>
                </label>
                <input
                  type="text"
                  placeholder="e.g. PRJ-ORION"
                  value={newProjectCode}
                  onChange={(e) => setNewProjectCode(e.target.value.toUpperCase())}
                  className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg font-mono focus:outline-none focus:ring-2 focus:ring-brand-500"
                  required
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1">
                  Project Name <span className="text-rose-500">*</span>
                </label>
                <input
                  type="text"
                  placeholder="e.g. Orion NextGen Gateway"
                  value={newProjectName}
                  onChange={(e) => setNewProjectName(e.target.value)}
                  className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500"
                  required
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1">Department</label>
                <input
                  type="text"
                  placeholder="e.g. Infrastructure Platform"
                  value={newProjectDept}
                  onChange={(e) => setNewProjectDept(e.target.value)}
                  className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1">Description</label>
                <textarea
                  placeholder="Strategic scope and architectural goals of the project..."
                  rows={3}
                  value={newProjectDesc}
                  onChange={(e) => setNewProjectDesc(e.target.value)}
                  className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500"
                />
              </div>

              <div className="pt-2 flex items-center justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setShowCreateModal(false)}
                  className="px-3 py-2 text-xs text-slate-600 hover:bg-slate-100 rounded-lg font-medium transition-colors"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={creatingProject}
                  className="px-4 py-2 bg-brand-600 hover:bg-brand-700 disabled:bg-slate-300 text-white text-xs font-semibold rounded-lg shadow-sm transition-colors flex items-center gap-1.5"
                >
                  {creatingProject ? (
                    <>
                      <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                      Creating...
                    </>
                  ) : (
                    <>
                      <Plus className="w-3.5 h-3.5" />
                      Create Project
                    </>
                  )}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
