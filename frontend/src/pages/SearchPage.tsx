import React, { useState, useEffect, useRef } from 'react';
import { useSearchParams } from 'react-router-dom';
import { api } from '../services/api';
import {
  SearchMode,
  SearchFiltersDTO,
  SearchResultItemDTO,
  IntelligenceSearchResponse,
  SearchFilterOptionsDTO,
  SavedSearchDTO,
  ContradictionClusterDTO,
} from '../types';
import { UncertaintyBadge } from '../components/common/UncertaintyBadge';
import { ValidationBadge } from '../components/common/ValidationBadge';
import { EvidenceCitationCard } from '../components/common/EvidenceCitationCard';
import { LoadingState } from '../components/common/LoadingState';
import { EmptyState } from '../components/common/EmptyState';
import {
  Search,
  Filter,
  Sparkles,
  Calendar,
  AlertTriangle,
  Bookmark,
  BookmarkPlus,
  Trash2,
  X,
  ChevronDown,
  ChevronRight,
  ShieldCheck,
  FileText,
  User,
  FolderGit2,
  CheckCircle2,
  Clock,
  ExternalLink,
  SlidersHorizontal,
  RefreshCw,
  Info,
  Scale,
} from 'lucide-react';

export const SearchPage: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const queryParam = searchParams.get('q') || '';
  const modeParam = (searchParams.get('mode') as SearchMode) || 'HYBRID';

  // Core Search State
  const [queryText, setQueryText] = useState(queryParam);
  const [searchMode, setSearchMode] = useState<SearchMode>(modeParam);
  const [activeTab, setActiveTab] = useState<string>('ALL');
  const [sortBy, setSortBy] = useState<'relevance' | 'date_desc' | 'date_asc' | 'authority'>('relevance');

  // Filters State
  const [filterOptions, setFilterOptions] = useState<SearchFilterOptionsDTO | null>(null);
  const [filters, setFilters] = useState<SearchFiltersDTO>({
    include_superseded: true,
  });
  const [asOfDate, setAsOfDate] = useState<string>('');
  const [showFilterDrawer, setShowFilterDrawer] = useState(true);

  // Results & Response State
  const [searchResponse, setSearchResponse] = useState<IntelligenceSearchResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Suggestions State
  const [suggestions, setSuggestions] = useState<string[]>([]);
  const [showSuggestions, setShowSuggestions] = useState(false);
  const searchInputRef = useRef<HTMLInputElement>(null);

  // Saved Searches State
  const [savedSearches, setSavedSearches] = useState<SavedSearchDTO[]>([]);
  const [showSavedModal, setShowSavedModal] = useState(false);
  const [savedSearchName, setSavedSearchName] = useState('');
  const [savingSearch, setSavingSearch] = useState(false);
  const [showSavedListDrawer, setShowSavedListDrawer] = useState(false);

  // Selected Result for Detail Modal
  const [selectedResult, setSelectedResult] = useState<SearchResultItemDTO | null>(null);
  const [expandedEvidenceIds, setExpandedEvidenceIds] = useState<Set<string>>(new Set());

  // Load filter options and saved searches on mount
  useEffect(() => {
    loadFilterOptions();
    loadSavedSearches();
  }, []);

  // Handle URL changes
  useEffect(() => {
    if (queryParam) {
      setQueryText(queryParam);
      runSearch(queryParam, modeParam);
    }
  }, [queryParam, modeParam]);

  const loadFilterOptions = async () => {
    try {
      const opts = await api.getSearchFilterOptions();
      setFilterOptions(opts);
    } catch (err: any) {
      console.warn('Could not load filter options:', err);
    }
  };

  const loadSavedSearches = async () => {
    try {
      const list = await api.listSavedSearches();
      setSavedSearches(list);
    } catch (err: any) {
      console.warn('Could not load saved searches:', err);
    }
  };

  // Suggestions Fetch
  const handleQueryInputChange = async (val: string) => {
    setQueryText(val);
    if (val.trim().length >= 2) {
      try {
        const resp = await api.getSearchSuggestions(val.trim());
        setSuggestions(resp.suggestions || []);
        setShowSuggestions(true);
      } catch {
        setSuggestions([]);
      }
    } else {
      setSuggestions([]);
      setShowSuggestions(false);
    }
  };

  const runSearch = async (overrideQuery?: string, overrideMode?: SearchMode) => {
    const q = overrideQuery !== undefined ? overrideQuery : queryText;
    const mode = overrideMode || searchMode;
    if (!q.trim()) return;

    setLoading(true);
    setError(null);
    setShowSuggestions(false);

    // Sync to URL
    setSearchParams({ q, mode });

    try {
      const activeFilters: SearchFiltersDTO = {
        ...filters,
        as_of_date: asOfDate ? new Date(asOfDate).toISOString() : undefined,
        record_types: activeTab !== 'ALL' ? [activeTab] : undefined,
      };

      const resp = await api.executeIntelligenceSearch({
        query: q.trim(),
        search_mode: mode,
        filters: activeFilters,
        sort_by: sortBy,
        page: 1,
        page_size: 30,
        as_of_date: asOfDate ? new Date(asOfDate).toISOString() : undefined,
      });

      setSearchResponse(resp);
    } catch (err: any) {
      setError(err.message || 'Intelligence search execution failed.');
    } finally {
      setLoading(false);
    }
  };

  const handleFormSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    runSearch();
  };

  const handleSaveSearch = async () => {
    if (!savedSearchName.trim() || !queryText.trim()) return;
    setSavingSearch(true);
    try {
      await api.createSavedSearch({
        name: savedSearchName.trim(),
        query_text: queryText.trim(),
        search_mode: searchMode,
        filters: filters,
        sharing_scope: 'PRIVATE',
      });
      setSavedSearchName('');
      setShowSavedModal(false);
      await loadSavedSearches();
    } catch (err: any) {
      alert(`Failed to save search: ${err.message}`);
    } finally {
      setSavingSearch(false);
    }
  };

  const handleLoadSavedSearch = (s: SavedSearchDTO) => {
    setQueryText(s.query_text);
    setSearchMode((s.search_mode as SearchMode) || 'HYBRID');
    setFilters(s.filters || {});
    setShowSavedListDrawer(false);
    runSearch(s.query_text, (s.search_mode as SearchMode) || 'HYBRID');
  };

  const handleDeleteSavedSearch = async (id: string, e: React.MouseEvent) => {
    e.stopPropagation();
    if (!window.confirm('Delete this saved search?')) return;
    try {
      await api.deleteSavedSearch(id);
      await loadSavedSearches();
    } catch (err: any) {
      alert(`Failed to delete saved search: ${err.message}`);
    }
  };

  const toggleEvidence = (id: string, e: React.MouseEvent) => {
    e.stopPropagation();
    setExpandedEvidenceIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const clearAllFilters = () => {
    setFilters({ include_superseded: true });
    setAsOfDate('');
    setActiveTab('ALL');
  };

  // Filter results by active tab
  const displayedResults = searchResponse
    ? activeTab === 'ALL'
      ? searchResponse.results
      : searchResponse.results.filter((r) => r.result_type.toUpperCase() === activeTab.toUpperCase())
    : [];

  const sampleQueries = [
    'Why did we delay the Phoenix launch?',
    'Who approved the infrastructure budget?',
    'What is the current policy on remote work?',
    'Decisions involving Project Titan launch date',
    'What did the organization decide about cloud migration last year?',
    'Which documents mention the Q4 budget adjustment?',
  ];

  return (
    <div className="max-w-7xl mx-auto space-y-6 pb-20">
      {/* Top Header & Intelligence Title */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-2xl font-bold text-slate-900 tracking-tight">Intelligence Search</h1>
            <span className="bg-blue-100 text-blue-700 text-[10px] font-semibold px-2 py-0.5 rounded-full flex items-center gap-1">
              <Sparkles className="w-3 h-3" /> Grounded RAG
            </span>
          </div>
          <p className="text-xs text-slate-500 mt-1">
            Search across organizational memory, decisions, claims, employees, and verifiable source evidence.
          </p>
        </div>

        {/* Saved Searches Button */}
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setShowSavedListDrawer(true)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-slate-700 bg-white border border-slate-200 rounded-lg hover:bg-slate-50 shadow-xs transition-colors"
          >
            <Bookmark className="w-3.5 h-3.5 text-blue-600" />
            Saved Searches ({savedSearches.length})
          </button>
        </div>
      </div>

      {/* Search Bar & Controls */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-4 space-y-3 relative">
        <form onSubmit={handleFormSubmit} className="space-y-3">
          <div className="relative">
            <div className="absolute inset-y-0 left-0 pl-3.5 flex items-center pointer-events-none text-slate-400">
              <Search className="w-5 h-5 text-blue-600" />
            </div>
            <input
              ref={searchInputRef}
              type="text"
              value={queryText}
              onChange={(e) => handleQueryInputChange(e.target.value)}
              placeholder="Ask an organizational question or search documents, decisions, people, and projects..."
              className="block w-full pl-11 pr-24 py-3 bg-slate-50/60 hover:bg-slate-50 focus:bg-white text-sm text-slate-900 border border-slate-200 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-500 outline-none transition-all"
            />
            <div className="absolute inset-y-0 right-1.5 flex items-center gap-1">
              {queryText && (
                <button
                  type="button"
                  onClick={() => {
                    setQueryText('');
                    setSuggestions([]);
                  }}
                  className="p-1 text-slate-400 hover:text-slate-600"
                >
                  <X className="w-4 h-4" />
                </button>
              )}
              <button
                type="submit"
                disabled={loading || !queryText.trim()}
                className="px-4 py-2 bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white text-xs font-semibold rounded-md shadow-xs transition-colors"
              >
                {loading ? 'Searching...' : 'Search'}
              </button>
            </div>
          </div>

          {/* Search Mode Selector Pills */}
          <div className="flex items-center justify-between flex-wrap gap-2 pt-1 border-t border-slate-100 text-xs">
            <div className="flex items-center gap-1.5 flex-wrap">
              <span className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider mr-1">
                Strategy:
              </span>
              {(['HYBRID', 'KEYWORD', 'SEMANTIC', 'ENTITY_AWARE', 'EVIDENCE', 'HISTORICAL'] as SearchMode[]).map(
                (mode) => (
                  <button
                    key={mode}
                    type="button"
                    onClick={() => {
                      setSearchMode(mode);
                      if (queryText.trim()) runSearch(queryText, mode);
                    }}
                    className={`px-2.5 py-1 rounded-md text-[11px] font-medium transition-colors ${
                      searchMode === mode
                        ? 'bg-blue-600 text-white shadow-xs'
                        : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                    }`}
                  >
                    {mode.replace('_', ' ')}
                  </button>
                )
              )}
            </div>

            {/* As-Of Date (Bitemporal) Picker */}
            <div className="flex items-center gap-2">
              <label className="text-[11px] font-medium text-slate-500 flex items-center gap-1">
                <Calendar className="w-3.5 h-3.5 text-slate-400" />
                As-Of Date:
              </label>
              <input
                type="date"
                value={asOfDate}
                onChange={(e) => {
                  setAsOfDate(e.target.value);
                  if (queryText.trim()) {
                    runSearch(queryText, searchMode);
                  }
                }}
                className="text-xs bg-slate-50 border border-slate-200 rounded px-2 py-1 text-slate-700 focus:outline-blue-500"
              />
              {asOfDate && (
                <button
                  type="button"
                  onClick={() => setAsOfDate('')}
                  className="text-[10px] text-slate-400 hover:text-slate-600"
                  title="Clear as-of date"
                >
                  <X className="w-3 h-3" />
                </button>
              )}
            </div>
          </div>
        </form>

        {/* Suggestions Autocomplete Dropdown */}
        {showSuggestions && suggestions.length > 0 && (
          <div className="absolute top-16 left-4 right-4 bg-white border border-slate-200 rounded-lg shadow-lg z-30 p-2 text-xs space-y-1">
            <div className="px-2 py-1 text-[10px] font-semibold text-slate-400 uppercase tracking-wider">
              Search Suggestions
            </div>
            {suggestions.map((s, idx) => (
              <div
                key={idx}
                onClick={() => {
                  setQueryText(s);
                  setShowSuggestions(false);
                  runSearch(s);
                }}
                className="px-3 py-2 rounded hover:bg-slate-50 cursor-pointer flex items-center justify-between text-slate-700"
              >
                <span>{s}</span>
                <ChevronRight className="w-3.5 h-3.5 text-slate-300" />
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Main Grid: Filters Sidebar + Results Column */}
      <div className="grid grid-cols-1 lg:grid-cols-4 gap-6 items-start">
        {/* Filters Sidebar */}
        <div className={`lg:col-span-1 space-y-4 ${showFilterDrawer ? 'block' : 'hidden lg:block'}`}>
          <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs space-y-4 text-xs">
            <div className="flex items-center justify-between pb-2 border-b border-slate-100">
              <span className="font-semibold text-slate-800 flex items-center gap-1.5">
                <SlidersHorizontal className="w-3.5 h-3.5 text-blue-600" />
                Filters
              </span>
              <button
                type="button"
                onClick={clearAllFilters}
                className="text-[11px] text-blue-600 hover:underline font-medium"
              >
                Reset All
              </button>
            </div>

            {/* Project Filter */}
            <div className="space-y-1">
              <label className="font-medium text-slate-600 block">Project</label>
              <select
                value={filters.project_id || ''}
                onChange={(e) => {
                  setFilters({ ...filters, project_id: e.target.value || undefined });
                }}
                className="w-full bg-slate-50 border border-slate-200 rounded px-2.5 py-1.5 text-slate-700"
              >
                <option value="">All Projects</option>
                {filterOptions?.projects.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name} ({p.code})
                  </option>
                ))}
              </select>
            </div>

            {/* Department Filter */}
            <div className="space-y-1">
              <label className="font-medium text-slate-600 block">Department</label>
              <select
                value={filters.department || ''}
                onChange={(e) => setFilters({ ...filters, department: e.target.value || undefined })}
                className="w-full bg-slate-50 border border-slate-200 rounded px-2.5 py-1.5 text-slate-700"
              >
                <option value="">All Departments</option>
                {filterOptions?.departments.map((d) => (
                  <option key={d} value={d}>
                    {d}
                  </option>
                ))}
              </select>
            </div>

            {/* Decision Status */}
            <div className="space-y-1">
              <label className="font-medium text-slate-600 block">Decision Status</label>
              <select
                value={filters.decision_status || ''}
                onChange={(e) => setFilters({ ...filters, decision_status: e.target.value || undefined })}
                className="w-full bg-slate-50 border border-slate-200 rounded px-2.5 py-1.5 text-slate-700"
              >
                <option value="">All Statuses</option>
                <option value="APPROVED">Approved</option>
                <option value="PENDING">Pending</option>
                <option value="REJECTED">Rejected</option>
                <option value="SUPERSEDED">Superseded</option>
              </select>
            </div>

            {/* Quality & Integrity Checkboxes */}
            <div className="pt-2 border-t border-slate-100 space-y-2">
              <span className="font-medium text-slate-600 block">Evidence & Quality</span>

              <label className="flex items-center gap-2 cursor-pointer text-slate-700">
                <input
                  type="checkbox"
                  checked={Boolean(filters.verified_only)}
                  onChange={(e) => setFilters({ ...filters, verified_only: e.target.checked })}
                  className="rounded text-blue-600 focus:ring-blue-500"
                />
                <span>Verified evidence only</span>
              </label>

              <label className="flex items-center gap-2 cursor-pointer text-slate-700">
                <input
                  type="checkbox"
                  checked={Boolean(filters.has_conflicts_only)}
                  onChange={(e) => setFilters({ ...filters, has_conflicts_only: e.target.checked })}
                  className="rounded text-amber-600 focus:ring-amber-500"
                />
                <span>Conflicting evidence only</span>
              </label>

              <label className="flex items-center gap-2 cursor-pointer text-slate-700">
                <input
                  type="checkbox"
                  checked={Boolean(filters.requires_review_only)}
                  onChange={(e) => setFilters({ ...filters, requires_review_only: e.target.checked })}
                  className="rounded text-rose-600 focus:ring-rose-500"
                />
                <span>Requires human review</span>
              </label>

              <label className="flex items-center gap-2 cursor-pointer text-slate-700">
                <input
                  type="checkbox"
                  checked={Boolean(filters.include_superseded)}
                  onChange={(e) => setFilters({ ...filters, include_superseded: e.target.checked })}
                  className="rounded text-slate-600 focus:ring-slate-500"
                />
                <span>Include superseded records</span>
              </label>
            </div>

            {/* Apply Filters Button */}
            <button
              type="button"
              onClick={() => runSearch()}
              className="w-full py-2 bg-slate-900 hover:bg-slate-800 text-white font-medium rounded-lg transition-colors flex items-center justify-center gap-1.5"
            >
              <Filter className="w-3.5 h-3.5" /> Apply Filters
            </button>
          </div>
        </div>

        {/* Results Column */}
        <div className="lg:col-span-3 space-y-4">
          {/* Active Filter Chips & Actions Bar */}
          <div className="bg-white rounded-xl border border-slate-200 p-3 shadow-xs flex items-center justify-between flex-wrap gap-2 text-xs">
            {/* Category / Facet Tabs */}
            <div className="flex items-center gap-1 overflow-x-auto pb-1 sm:pb-0">
              {[
                { id: 'ALL', label: 'All Results' },
                { id: 'DECISION', label: 'Decisions' },
                { id: 'CLAIM', label: 'Claims' },
                { id: 'DOCUMENT', label: 'Documents' },
                { id: 'EMPLOYEE', label: 'People' },
                { id: 'PROJECT', label: 'Projects' },
                { id: 'EVIDENCE', label: 'Evidence' },
              ].map((tab) => (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setActiveTab(tab.id)}
                  className={`px-3 py-1.5 rounded-md font-medium transition-colors whitespace-nowrap ${
                    activeTab === tab.id
                      ? 'bg-blue-50 text-blue-700 border border-blue-200 shadow-xs'
                      : 'text-slate-600 hover:bg-slate-100'
                  }`}
                >
                  {tab.label}
                </button>
              ))}
            </div>

            {/* Sort & Save Button */}
            <div className="flex items-center gap-2 ml-auto">
              <select
                value={sortBy}
                onChange={(e) => {
                  setSortBy(e.target.value as any);
                  if (queryText.trim()) runSearch();
                }}
                className="bg-slate-50 border border-slate-200 rounded px-2 py-1 text-slate-700 text-xs"
              >
                <option value="relevance">Sort: Most Relevant</option>
                <option value="date_desc">Sort: Newest Date</option>
                <option value="date_asc">Sort: Oldest Date</option>
                <option value="authority">Sort: High Authority</option>
              </select>

              {searchResponse && (
                <button
                  type="button"
                  onClick={() => setShowSavedModal(true)}
                  className="px-2.5 py-1 text-slate-700 border border-slate-200 hover:bg-slate-50 rounded flex items-center gap-1"
                  title="Save this search"
                >
                  <BookmarkPlus className="w-3.5 h-3.5 text-blue-600" /> Save
                </button>
              )}
            </div>
          </div>

          {/* Results Summary & Metadata */}
          {searchResponse && (
            <div className="flex items-center justify-between text-xs text-slate-500 px-1">
              <div>
                Found <strong className="text-slate-800">{displayedResults.length}</strong> result(s) in{' '}
                <span className="font-mono">{searchResponse.execution_duration_ms} ms</span>
                {asOfDate && (
                  <span className="ml-2 bg-amber-50 text-amber-700 px-1.5 py-0.5 rounded border border-amber-200">
                    Bitemporal As-Of: {asOfDate}
                  </span>
                )}
              </div>
              <div className="text-[11px] text-slate-400">
                Intent: <span className="font-semibold text-slate-600">{searchResponse.query_understanding.interpreted_intent}</span>
              </div>
            </div>
          )}

          {/* Contradiction Warning Banner (If Any Detected) */}
          {searchResponse && searchResponse.contradictions_detected.length > 0 && (
            <div className="bg-amber-50/90 border border-amber-200 rounded-xl p-4 space-y-3">
              <div className="flex items-center gap-2 text-amber-800 font-semibold text-sm">
                <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0" />
                <span>Conflicting Organizational Records Detected ({searchResponse.contradictions_detected.length})</span>
              </div>
              <p className="text-xs text-amber-700">
                The search discovered multiple contradictory evidence sources regarding dates, figures, or policies.
                Both viewpoints are presented with their respective citations and validity periods without taking sides.
              </p>
              <div className="space-y-2">
                {searchResponse.contradictions_detected.map((cluster) => (
                  <div key={cluster.cluster_id} className="bg-white/90 p-3 rounded-lg border border-amber-200 text-xs space-y-1">
                    <div className="font-semibold text-slate-800">{cluster.title}</div>
                    <p className="text-slate-600">{cluster.description}</p>
                    <div className="flex items-center gap-2 text-[10px] text-amber-600 font-medium pt-1">
                      <Scale className="w-3 h-3" /> Severity: {cluster.severity} | Category: {cluster.conflict_type}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Loading State */}
          {loading && <LoadingState message="Executing hybrid multi-vector retrieval across organizational memory..." />}

          {/* Error State */}
          {error && !loading && (
            <div className="p-4 bg-rose-50 border border-rose-200 rounded-xl text-xs text-rose-700 flex items-start gap-2">
              <AlertTriangle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
              <div>
                <span className="font-semibold">Search Error: </span>
                {error}
                <button
                  type="button"
                  onClick={() => runSearch()}
                  className="block mt-2 text-blue-600 hover:underline font-medium"
                >
                  Retry Search
                </button>
              </div>
            </div>
          )}

          {/* Empty Initial State (No search run yet) */}
          {!loading && !searchResponse && !error && (
            <div className="bg-white rounded-xl border border-slate-200 p-8 text-center space-y-4">
              <div className="w-12 h-12 bg-blue-50 text-blue-600 rounded-full flex items-center justify-center mx-auto">
                <Search className="w-6 h-6" />
              </div>
              <div>
                <h3 className="text-base font-semibold text-slate-800">Search The Missing Context</h3>
                <p className="text-xs text-slate-500 mt-1 max-w-md mx-auto">
                  Type a natural language question or keywords above to discover verified organizational knowledge,
                  decisions, and supporting evidence.
                </p>
              </div>
              <div className="pt-2 text-left max-w-lg mx-auto">
                <span className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider block mb-2">
                  Sample Enterprise Inquiries:
                </span>
                <div className="space-y-1.5">
                  {sampleQueries.map((sq, i) => (
                    <button
                      key={i}
                      type="button"
                      onClick={() => {
                        setQueryText(sq);
                        runSearch(sq);
                      }}
                      className="w-full text-left text-xs px-3 py-2 bg-slate-50 hover:bg-blue-50 hover:text-blue-700 rounded border border-slate-100 transition-colors flex items-center justify-between"
                    >
                      <span>"{sq}"</span>
                      <ChevronRight className="w-3.5 h-3.5 text-slate-400" />
                    </button>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* No Results Found */}
          {!loading && searchResponse && displayedResults.length === 0 && (
            <div className="bg-white rounded-xl border border-slate-200 p-8 text-center space-y-3">
              <EmptyState
                title="No organizational knowledge found"
                description={`No results matched "${queryText}" with current filters.`}
              />
              {searchResponse.suggestions.length > 0 && (
                <div className="pt-2 text-left max-w-md mx-auto">
                  <span className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider block mb-1">
                    Suggestions to refine:
                  </span>
                  <ul className="list-disc list-inside text-xs text-slate-600 space-y-1">
                    {searchResponse.suggestions.map((sug, i) => (
                      <li key={i}>{sug}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}

          {/* Search Results List */}
          {!loading && displayedResults.length > 0 && (
            <div className="space-y-3">
              {displayedResults.map((item) => (
                <div
                  key={item.id}
                  onClick={() => setSelectedResult(item)}
                  className="bg-white rounded-xl border border-slate-200 hover:border-blue-300 p-4 transition-all shadow-xs hover:shadow-sm cursor-pointer space-y-2.5 relative"
                >
                  {/* Result Header */}
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex items-center gap-2 min-w-0">
                      <span
                        className={`text-[10px] font-bold px-2 py-0.5 rounded tracking-wide uppercase ${
                          item.result_type === 'DECISION'
                            ? 'bg-purple-100 text-purple-700'
                            : item.result_type === 'DOCUMENT'
                            ? 'bg-blue-100 text-blue-700'
                            : item.result_type === 'EMPLOYEE'
                            ? 'bg-emerald-100 text-emerald-700'
                            : item.result_type === 'PROJECT'
                            ? 'bg-indigo-100 text-indigo-700'
                            : 'bg-slate-100 text-slate-700'
                        }`}
                      >
                        {item.result_type}
                      </span>
                      <h3 className="text-sm font-semibold text-slate-900 truncate" title={item.title}>
                        {item.title}
                      </h3>
                    </div>

                    {/* Badges */}
                    <div className="flex items-center gap-1.5 shrink-0">
                      {item.has_contradiction && (
                        <span className="inline-flex items-center gap-1 text-[10px] font-semibold px-2 py-0.5 rounded bg-amber-50 text-amber-700 border border-amber-200">
                          <AlertTriangle className="w-3 h-3 text-amber-600" />
                          Conflict
                        </span>
                      )}

                      {item.is_superseded && (
                        <span className="inline-flex items-center gap-1 text-[10px] font-medium px-2 py-0.5 rounded bg-slate-100 text-slate-600 border border-slate-200">
                          <Clock className="w-3 h-3" />
                          Superseded
                        </span>
                      )}

                      <ValidationBadge status={item.validation_status} />
                    </div>
                  </div>

                  {/* Snippet / Description */}
                  <p className="text-xs text-slate-600 leading-relaxed font-sans line-clamp-3">
                    {item.snippet}
                  </p>

                  {/* Why this result? Transparent Explanation */}
                  <div className="flex items-center gap-1.5 text-[11px] text-blue-700 bg-blue-50/60 px-2.5 py-1.5 rounded-md border border-blue-100/80">
                    <Info className="w-3.5 h-3.5 shrink-0 text-blue-500" />
                    <span className="truncate">
                      <strong>Relevance:</strong> {item.relevance_explanation}
                    </span>
                  </div>

                  {/* Metadata Row & Evidence Toggle */}
                  <div className="flex items-center justify-between text-[11px] text-slate-400 pt-1 border-t border-slate-100">
                    <div className="flex items-center gap-3">
                      {item.valid_at && (
                        <span className="flex items-center gap-1">
                          <Calendar className="w-3 h-3" />
                          {new Date(item.valid_at).toLocaleDateString()}
                        </span>
                      )}
                      {item.authority_status && (
                        <span className="flex items-center gap-1 text-emerald-600 font-medium">
                          <ShieldCheck className="w-3 h-3" /> Authority Verified
                        </span>
                      )}
                      <span className="text-[10px] bg-slate-100 px-1.5 py-0.5 rounded font-mono">
                        Score: {Math.round(item.relevance_score * 100)}%
                      </span>
                    </div>

                    {/* Evidence Toggle Button */}
                    {item.source_document_id && (
                      <button
                        type="button"
                        onClick={(e) => toggleEvidence(item.id, e)}
                        className="text-blue-600 hover:text-blue-800 font-medium flex items-center gap-1"
                      >
                        <FileText className="w-3 h-3" />
                        {expandedEvidenceIds.has(item.id) ? 'Hide Evidence' : 'Inspect Evidence'}
                      </button>
                    )}
                  </div>

                  {/* Inline Expanded Evidence Citation Card */}
                  {expandedEvidenceIds.has(item.id) && item.source_document_id && (
                    <div className="pt-2" onClick={(e) => e.stopPropagation()}>
                      <EvidenceCitationCard
                        documentId={item.source_document_id}
                        documentName={item.source_document_name}
                        chunkId={item.source_chunk_id}
                        pageNumber={item.page_number}
                        charOffsets={item.char_offsets}
                        exactQuote={item.exact_quote}
                        verificationStatus={item.validation_status}
                        highlightTerms={item.highlighted_terms}
                      />
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Result Detail Slide-Over Modal */}
      {selectedResult && (
        <div className="fixed inset-0 bg-slate-900/50 backdrop-blur-xs z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl border border-slate-200 shadow-xl max-w-2xl w-full max-h-[85vh] overflow-y-auto p-6 space-y-4">
            <div className="flex items-start justify-between">
              <div>
                <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-blue-100 text-blue-700 uppercase">
                  {selectedResult.result_type}
                </span>
                <h2 className="text-lg font-bold text-slate-900 mt-1">{selectedResult.title}</h2>
              </div>
              <button
                type="button"
                onClick={() => setSelectedResult(null)}
                className="p-1 text-slate-400 hover:text-slate-600 rounded"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {/* Explanation */}
            <div className="p-3 bg-blue-50 border border-blue-100 rounded-lg text-xs text-blue-800">
              <strong>Match Rationale:</strong> {selectedResult.relevance_explanation}
            </div>

            {/* Full text */}
            <div className="space-y-1">
              <label className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                Full Statement / Description
              </label>
              <div className="bg-slate-50 p-3 rounded-lg border border-slate-200 text-xs text-slate-800 whitespace-pre-wrap leading-relaxed">
                {selectedResult.snippet}
              </div>
            </div>

            {/* Evidence Citation */}
            {selectedResult.source_document_id && (
              <div className="space-y-1">
                <label className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                  Supporting Document Evidence
                </label>
                <EvidenceCitationCard
                  documentId={selectedResult.source_document_id}
                  documentName={selectedResult.source_document_name}
                  chunkId={selectedResult.source_chunk_id}
                  pageNumber={selectedResult.page_number}
                  charOffsets={selectedResult.char_offsets}
                  exactQuote={selectedResult.exact_quote}
                  verificationStatus={selectedResult.validation_status}
                  highlightTerms={selectedResult.highlighted_terms}
                />
              </div>
            )}

            {/* Contradiction details */}
            {selectedResult.has_contradiction && selectedResult.contradiction_summary && (
              <div className="p-3 bg-amber-50 border border-amber-200 rounded-lg text-xs text-amber-800 space-y-1">
                <div className="font-semibold flex items-center gap-1.5">
                  <AlertTriangle className="w-3.5 h-3.5 text-amber-600" /> Contradiction Summary
                </div>
                <p>{selectedResult.contradiction_summary}</p>
              </div>
            )}

            <div className="pt-2 border-t border-slate-100 flex justify-end">
              <button
                type="button"
                onClick={() => setSelectedResult(null)}
                className="px-4 py-2 bg-slate-900 text-white rounded-lg text-xs font-medium hover:bg-slate-800"
              >
                Close Details
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Save Search Modal */}
      {showSavedModal && (
        <div className="fixed inset-0 bg-slate-900/50 backdrop-blur-xs z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl border border-slate-200 shadow-xl max-w-md w-full p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold text-slate-900 flex items-center gap-1.5">
                <BookmarkPlus className="w-4 h-4 text-blue-600" /> Save Intelligence Search
              </h3>
              <button
                type="button"
                onClick={() => setShowSavedModal(false)}
                className="p-1 text-slate-400 hover:text-slate-600"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <p className="text-xs text-slate-500">
              Save this search query and active filter configuration to quickly re-execute it later.
            </p>

            <div className="space-y-1">
              <label className="text-xs font-medium text-slate-700">Search Name</label>
              <input
                type="text"
                value={savedSearchName}
                onChange={(e) => setSavedSearchName(e.target.value)}
                placeholder="e.g. Phoenix Launch Decisions Q3"
                className="w-full px-3 py-2 border border-slate-200 rounded-lg text-xs text-slate-900 focus:outline-blue-500"
              />
            </div>

            <div className="bg-slate-50 p-2.5 rounded text-xs space-y-1 text-slate-600">
              <div>
                <strong>Query:</strong> "{queryText}"
              </div>
              <div>
                <strong>Mode:</strong> {searchMode}
              </div>
              {filters.project_id && <div><strong>Project Filter:</strong> Active</div>}
            </div>

            <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-100">
              <button
                type="button"
                onClick={() => setShowSavedModal(false)}
                className="px-3 py-1.5 text-xs text-slate-600 hover:bg-slate-100 rounded-md"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={savingSearch || !savedSearchName.trim()}
                onClick={handleSaveSearch}
                className="px-4 py-1.5 text-xs font-semibold text-white bg-blue-600 hover:bg-blue-700 disabled:opacity-50 rounded-md"
              >
                {savingSearch ? 'Saving...' : 'Save Search'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Saved Searches Drawer / List Modal */}
      {showSavedListDrawer && (
        <div className="fixed inset-0 bg-slate-900/50 backdrop-blur-xs z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl border border-slate-200 shadow-xl max-w-lg w-full max-h-[80vh] overflow-y-auto p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold text-slate-900 flex items-center gap-1.5">
                <Bookmark className="w-4 h-4 text-blue-600" /> Your Saved Searches ({savedSearches.length})
              </h3>
              <button
                type="button"
                onClick={() => setShowSavedListDrawer(false)}
                className="p-1 text-slate-400 hover:text-slate-600"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {savedSearches.length === 0 ? (
              <p className="text-xs text-slate-400 py-4 text-center">No saved searches yet.</p>
            ) : (
              <div className="space-y-2">
                {savedSearches.map((s) => (
                  <div
                    key={s.id}
                    onClick={() => handleLoadSavedSearch(s)}
                    className="p-3 bg-slate-50 hover:bg-blue-50/70 border border-slate-200 hover:border-blue-200 rounded-lg cursor-pointer transition-colors flex items-center justify-between text-xs"
                  >
                    <div>
                      <div className="font-semibold text-slate-800">{s.name}</div>
                      <div className="text-slate-500 font-mono text-[11px] mt-0.5">"{s.query_text}"</div>
                      <div className="text-[10px] text-slate-400 mt-1">
                        Mode: {s.search_mode} | Saved {new Date(s.created_at).toLocaleDateString()}
                      </div>
                    </div>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={(e) => handleDeleteSavedSearch(s.id, e)}
                        className="p-1.5 text-slate-400 hover:text-rose-600 rounded"
                        title="Delete saved search"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                      <ChevronRight className="w-4 h-4 text-slate-400" />
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
