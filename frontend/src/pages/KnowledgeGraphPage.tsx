import React, { useState, useEffect } from 'react';
import { api } from '../services/api';
import {
  GraphExploreResponse,
  GraphNodeDTO,
  RelationshipDTO,
  GraphIntegrityReportDTO,
  RelationshipReviewQueueItem,
  GraphPathsResponse,
} from '../types';
import { ValidationBadge } from '../components/common/ValidationBadge';
import { LoadingState } from '../components/common/LoadingState';
import {
  Network,
  ZoomIn,
  ZoomOut,
  RotateCcw,
  Search,
  Filter,
  Layers,
  FileText,
  Scale,
  Calendar,
  Users,
  FolderGit2,
  X,
  ExternalLink,
  ShieldCheck,
  AlertTriangle,
  CheckCircle2,
  XCircle,
  HelpCircle,
  Clock,
  Sparkles,
  ArrowRight,
  GitBranch,
  Quote,
} from 'lucide-react';

const TYPE_COLORS: Record<string, string> = {
  DECISION: '#9333ea', // purple
  CLAIM: '#2563eb',    // blue
  EVENT: '#d97706',    // amber
  ENTITY: '#059669',   // emerald
  PROJECT: '#0891b2',  // cyan
  DOCUMENT: '#475569', // slate
};

export const KnowledgeGraphPage: React.FC = () => {
  const [activeTab, setActiveTab] = useState<'explorer' | 'review' | 'integrity' | 'paths'>('explorer');

  // Graph Explorer State
  const [graphData, setGraphData] = useState<GraphExploreResponse | null>(null);
  const [selectedNode, setSelectedNode] = useState<GraphNodeDTO | null>(null);
  const [selectedEdge, setSelectedEdge] = useState<RelationshipDTO | null>(null);
  const [rootNodeId, setRootNodeId] = useState<string>('rec-demo-prj-alpha');
  const [selectedProjectId, setSelectedProjectId] = useState<string>('');
  const [projectsList, setProjectsList] = useState<{ id: string; project_code: string; name: string }[]>([]);
  const [maxDepth, setMaxDepth] = useState<number>(2);
  const [filterType, setFilterType] = useState<string>('ALL');
  const [statusFilter, setStatusFilter] = useState<string>('ALL');
  const [nodeTypeFilter, setNodeTypeFilter] = useState<string>('ALL');
  const [searchTerm, setSearchTerm] = useState<string>('');
  const [zoomLevel, setZoomLevel] = useState<number>(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [seeding, setSeeding] = useState(false);
  const [seedNotice, setSeedNotice] = useState<string | null>(null);

  // Review Queue State
  const [reviewQueue, setReviewQueue] = useState<RelationshipReviewQueueItem[]>([]);
  const [reviewLoading, setReviewLoading] = useState(false);
  const [disputeModalRel, setDisputeModalRel] = useState<RelationshipDTO | null>(null);
  const [disputeReasonInput, setDisputeReasonInput] = useState('');

  // Integrity State
  const [integrityReport, setIntegrityReport] = useState<GraphIntegrityReportDTO | null>(null);
  const [integrityLoading, setIntegrityLoading] = useState(false);

  // Path Search State
  const [pathStartNode, setPathStartNode] = useState('rec-demo-alex');
  const [pathEndNode, setPathEndNode] = useState('rec-demo-prj-beta');
  const [pathResults, setPathResults] = useState<GraphPathsResponse | null>(null);
  const [pathLoading, setPathLoading] = useState(false);

  // Load projects list
  useEffect(() => {
    api.getProjects()
      .then((res) => {
        setProjectsList(res.items || []);
      })
      .catch((err) => console.error('Failed to load projects for graph:', err));
  }, []);

  useEffect(() => {
    if (activeTab === 'explorer') {
      loadGraph();
    } else if (activeTab === 'review') {
      loadReviewQueue();
    } else if (activeTab === 'integrity') {
      loadIntegrity();
    }
  }, [activeTab, rootNodeId, selectedProjectId, maxDepth, filterType, statusFilter]);

  const loadGraph = async (overrideRoot?: string, overrideProj?: string) => {
    setLoading(true);
    setError(null);
    try {
      const root = overrideRoot !== undefined ? overrideRoot : rootNodeId;
      const proj = overrideProj !== undefined ? overrideProj : selectedProjectId;
      const data = await api.getGraphExplore(
        root,
        maxDepth,
        filterType === 'ALL' ? undefined : filterType,
        statusFilter === 'ALL' ? undefined : statusFilter,
        proj || undefined
      );
      setGraphData(data);
      if (data.nodes.length > 0) {
        const stillPresent = data.nodes.find((n) => n.id === selectedNode?.id);
        setSelectedNode(stillPresent || data.nodes[0]);
      } else {
        setSelectedNode(null);
      }
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const loadReviewQueue = async () => {
    setReviewLoading(true);
    try {
      const data = await api.getGraphReviewQueue();
      setReviewQueue(data);
    } catch (err: any) {
      console.error(err);
    } finally {
      setReviewLoading(false);
    }
  };

  const loadIntegrity = async () => {
    setIntegrityLoading(true);
    try {
      const rep = await api.getGraphIntegrity();
      setIntegrityReport(rep);
    } catch (err: any) {
      console.error(err);
    } finally {
      setIntegrityLoading(false);
    }
  };

  const handleSeedDemo = async () => {
    setSeeding(true);
    try {
      const res = await api.seedGraphDemo();
      setSeedNotice(res.message || 'Section 19 Demonstration Scenario seeded successfully!');
      setRootNodeId('rec-demo-prj-alpha');
      await loadGraph();
      if (activeTab === 'integrity') loadIntegrity();
      if (activeTab === 'review') loadReviewQueue();
      setTimeout(() => setSeedNotice(null), 5000);
    } catch (err: any) {
      alert(`Seed failed: ${err.message}`);
    } finally {
      setSeeding(false);
    }
  };

  const handleVerify = async (relId: string) => {
    try {
      await api.verifyGraphRelationship(relId, 'Verified by authorized reviewer.');
      await loadGraph();
      if (activeTab === 'review') await loadReviewQueue();
      alert('Relationship successfully verified with evidence provenance.');
    } catch (err: any) {
      alert(`Verification failed: ${err.message}`);
    }
  };

  const handleReject = async (relId: string) => {
    try {
      await api.rejectGraphRelationship(relId, 'Rejected: unsupported by source evidence.');
      await loadGraph();
      if (activeTab === 'review') await loadReviewQueue();
      alert('Relationship marked as REJECTED.');
    } catch (err: any) {
      alert(`Rejection failed: ${err.message}`);
    }
  };

  const handleDispute = async () => {
    if (!disputeModalRel || !disputeReasonInput.trim()) return;
    try {
      await api.disputeGraphRelationship(disputeModalRel.id, disputeReasonInput.trim());
      setDisputeModalRel(null);
      setDisputeReasonInput('');
      await loadGraph();
      if (activeTab === 'review') await loadReviewQueue();
      alert('Relationship flagged as DISPUTED.');
    } catch (err: any) {
      alert(`Dispute failed: ${err.message}`);
    }
  };

  const handleSearchPaths = async () => {
    if (!pathStartNode || !pathEndNode) return;
    setPathLoading(true);
    try {
      const res = await api.getGraphPaths(pathStartNode, pathEndNode, 4);
      setPathResults(res);
    } catch (err: any) {
      alert(`Path search failed: ${err.message}`);
    } finally {
      setPathLoading(false);
    }
  };

  const handleSelectProjectRoot = (codeOrId: string) => {
    setSelectedProjectId(codeOrId);
    if (!codeOrId) {
      setRootNodeId('rec-demo-prj-alpha');
      loadGraph('rec-demo-prj-alpha', '');
    } else {
      const root = `rec-prj-${codeOrId.toLowerCase().replace('prj-', '')}`;
      setRootNodeId(root);
      loadGraph(root, codeOrId);
    }
  };

  const handleCenterOnNode = (nodeId: string) => {
    setRootNodeId(nodeId);
    setSelectedProjectId('');
    loadGraph(nodeId, '');
  };

  const filteredNodes = graphData?.nodes.filter((n) => {
    const matchesSearch =
      !searchTerm ||
      n.title.toLowerCase().includes(searchTerm.toLowerCase()) ||
      n.node_type?.toLowerCase().includes(searchTerm.toLowerCase());
    const matchesNodeType = nodeTypeFilter === 'ALL' || n.node_type === nodeTypeFilter;
    return matchesSearch && matchesNodeType;
  }) || [];

  return (
    <div className="space-y-6 max-w-7xl mx-auto pb-12">
      {/* Top Header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-xl font-bold text-slate-900 tracking-tight">Evidence-Backed Knowledge Graph</h2>
            <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-brand-50 text-brand-700 border border-brand-200">
              FEATURE 05 INTEGRITY
            </span>
          </div>
          <p className="text-xs text-slate-500 mt-1">
            Traverse verifiable organizational relationships, inspect supporting quotes, verify candidate edges, and monitor graph integrity.
          </p>
        </div>

        {/* Global Action: Seed Demonstration Scenario */}
        <div className="flex items-center gap-3">
          <button
            onClick={handleSeedDemo}
            disabled={seeding}
            className="flex items-center gap-2 px-3.5 py-2 bg-gradient-to-r from-purple-600 to-brand-600 hover:from-purple-700 hover:to-brand-700 text-white rounded-lg text-xs font-semibold shadow-sm transition-all disabled:opacity-50"
            title="Seed Section 19 demonstration scenario with Project Alpha, Alex, Priya, Project Beta, and ₹40L budget/revocation."
          >
            <Sparkles className="w-3.5 h-3.5" />
            {seeding ? 'Seeding...' : 'Seed Demo Scenario (Section 19)'}
          </button>
        </div>
      </div>

      {seedNotice && (
        <div className="p-3 bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs rounded-xl flex items-center justify-between animate-fade-in">
          <span className="flex items-center gap-2 font-medium">
            <CheckCircle2 className="w-4 h-4 text-emerald-600" />
            {seedNotice}
          </span>
          <button onClick={() => setSeedNotice(null)} className="text-emerald-600 hover:text-emerald-900">
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* Navigation Tabs */}
      <div className="flex border-b border-slate-200 space-x-6 text-xs font-semibold">
        <button
          onClick={() => setActiveTab('explorer')}
          className={`pb-3 flex items-center gap-2 ${
            activeTab === 'explorer'
              ? 'border-b-2 border-brand-600 text-brand-700 font-bold'
              : 'text-slate-500 hover:text-slate-800'
          }`}
        >
          <Network className="w-4 h-4" />
          Graph Explorer
        </button>
        <button
          onClick={() => setActiveTab('paths')}
          className={`pb-3 flex items-center gap-2 ${
            activeTab === 'paths'
              ? 'border-b-2 border-brand-600 text-brand-700 font-bold'
              : 'text-slate-500 hover:text-slate-800'
          }`}
        >
          <GitBranch className="w-4 h-4" />
          Multi-Hop Path Finder
        </button>
        <button
          onClick={() => setActiveTab('review')}
          className={`pb-3 flex items-center gap-2 ${
            activeTab === 'review'
              ? 'border-b-2 border-brand-600 text-brand-700 font-bold'
              : 'text-slate-500 hover:text-slate-800'
          }`}
        >
          <Scale className="w-4 h-4" />
          Review Queue
          {reviewQueue.length > 0 && (
            <span className="px-1.5 py-0.2 bg-amber-100 text-amber-800 rounded-full text-[10px]">
              {reviewQueue.length}
            </span>
          )}
        </button>
        <button
          onClick={() => setActiveTab('integrity')}
          className={`pb-3 flex items-center gap-2 ${
            activeTab === 'integrity'
              ? 'border-b-2 border-brand-600 text-brand-700 font-bold'
              : 'text-slate-500 hover:text-slate-800'
          }`}
        >
          <ShieldCheck className="w-4 h-4" />
          Graph Integrity Dashboard
        </button>
      </div>

      {/* TAB 1: GRAPH EXPLORER */}
      {activeTab === 'explorer' && (
        <div className="space-y-4">
          {/* Controls Bar */}
          <div className="flex flex-wrap items-center justify-between gap-3 bg-white p-3 rounded-xl border border-slate-200 text-xs shadow-sm">
            <div className="flex items-center gap-2.5 flex-1 min-w-[320px]">
              {/* Project Root Selector */}
              <div className="flex items-center gap-1.5 bg-slate-50 border border-slate-200 rounded-lg px-2.5 py-1.5">
                <span className="text-slate-500 font-medium">Root:</span>
                <select
                  value={selectedProjectId}
                  onChange={(e) => handleSelectProjectRoot(e.target.value)}
                  className="bg-transparent font-semibold text-brand-700 focus:outline-none cursor-pointer max-w-[170px] truncate"
                >
                  <option value="">Section 19 Demo Graph</option>
                  {projectsList.map((p) => (
                    <option key={p.id} value={p.project_code}>
                      {p.project_code} — {p.name}
                    </option>
                  ))}
                </select>
              </div>

              {/* Node Search */}
              <div className="relative flex-1">
                <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
                <input
                  type="text"
                  placeholder="Filter nodes..."
                  value={searchTerm}
                  onChange={(e) => setSearchTerm(e.target.value)}
                  className="w-full pl-8 pr-3 py-1.5 bg-slate-50 border border-slate-200 rounded-lg text-slate-700 placeholder:text-slate-400 focus:outline-none"
                />
              </div>

              {/* Node Type Filter */}
              <select
                value={nodeTypeFilter}
                onChange={(e) => setNodeTypeFilter(e.target.value)}
                className="bg-slate-50 border border-slate-200 rounded-lg px-2.5 py-1.5 text-slate-700 focus:outline-none font-medium"
              >
                <option value="ALL">All Node Types</option>
                <option value="PROJECT">PROJECT</option>
                <option value="DECISION">DECISION</option>
                <option value="CLAIM">CLAIM</option>
                <option value="EVENT">EVENT</option>
                <option value="ENTITY">ENTITY</option>
                <option value="DOCUMENT">DOCUMENT</option>
              </select>

              {/* Relationship Type Filter */}
              <select
                value={filterType}
                onChange={(e) => setFilterType(e.target.value)}
                className="bg-slate-50 border border-slate-200 rounded-lg px-2.5 py-1.5 text-slate-700 focus:outline-none"
              >
                <option value="ALL">All Relationships</option>
                <option value="OWNS">OWNS</option>
                <option value="APPROVED">APPROVED</option>
                <option value="PROPOSED">PROPOSED</option>
                <option value="AFFECTS">AFFECTS</option>
                <option value="DEPENDS_ON">DEPENDS_ON</option>
                <option value="REVERSES">REVERSES</option>
                <option value="SUPERSEDES">SUPERSEDES</option>
              </select>

              {/* Verification Status Filter */}
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="bg-slate-50 border border-slate-200 rounded-lg px-2.5 py-1.5 text-slate-700 focus:outline-none"
              >
                <option value="ALL">All Statuses</option>
                <option value="VERIFIED">VERIFIED Only</option>
                <option value="CANDIDATE">CANDIDATE Only</option>
                <option value="SUPERSEDED">SUPERSEDED Only</option>
                <option value="DISPUTED">DISPUTED Only</option>
              </select>
            </div>

            <div className="flex items-center gap-3">
              <div className="flex items-center gap-2 bg-slate-50 border border-slate-200 rounded-lg px-3 py-1.5 shadow-sm text-xs">
                <span className="text-slate-500 font-medium">Depth:</span>
                <select
                  value={maxDepth}
                  onChange={(e) => setMaxDepth(Number(e.target.value))}
                  className="bg-transparent font-bold text-brand-600 focus:outline-none cursor-pointer"
                >
                  <option value={1}>1 Hop</option>
                  <option value={2}>2 Hops</option>
                  <option value={3}>3 Hops</option>
                </select>
              </div>

              <div className="flex items-center gap-1 bg-white border border-slate-300 rounded-lg p-1 shadow-sm text-xs">
                <button
                  onClick={() => setZoomLevel((z) => Math.min(z + 0.15, 2))}
                  className="p-1 hover:bg-slate-100 rounded text-slate-600"
                  title="Zoom In"
                >
                  <ZoomIn className="w-4 h-4" />
                </button>
                <button
                  onClick={() => setZoomLevel((z) => Math.max(z - 0.15, 0.5))}
                  className="p-1 hover:bg-slate-100 rounded text-slate-600"
                  title="Zoom Out"
                >
                  <ZoomOut className="w-4 h-4" />
                </button>
                <button
                  onClick={() => setZoomLevel(1)}
                  className="p-1 hover:bg-slate-100 rounded text-slate-600"
                  title="Reset Zoom"
                >
                  <RotateCcw className="w-4 h-4" />
                </button>
              </div>
            </div>
          </div>

          {/* Visual Legend Bar */}
          <div className="flex flex-wrap items-center justify-between gap-3 text-[11px] bg-slate-100/90 px-4 py-2 rounded-xl border border-slate-200/80">
            <div className="flex flex-wrap items-center gap-3">
              <span className="text-slate-500 font-bold uppercase text-[10px] tracking-wider">Node Types:</span>
              {Object.entries(TYPE_COLORS).map(([type, color]) => (
                <span key={type} className="inline-flex items-center gap-1 text-slate-700 font-medium">
                  <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: color }}></span>
                  {type}
                </span>
              ))}
            </div>
            <div className="flex items-center gap-3 border-l border-slate-300 pl-3">
              <span className="text-slate-500 font-bold uppercase text-[10px] tracking-wider">Verification:</span>
              <span className="inline-flex items-center gap-1 text-slate-700 font-medium">
                <span className="w-2 h-2 rounded-full bg-emerald-500"></span> Verified
              </span>
              <span className="inline-flex items-center gap-1 text-slate-700 font-medium">
                <span className="w-2 h-2 rounded-full bg-amber-400"></span> Candidate
              </span>
              <span className="inline-flex items-center gap-1 text-slate-700 font-medium">
                <span className="w-2 h-2 rounded-full bg-rose-500"></span> Disputed
              </span>
              <span className="inline-flex items-center gap-1 text-slate-700 font-medium">
                <span className="w-2 h-2 rounded-full bg-slate-400"></span> Superseded
              </span>
            </div>
          </div>

          {loading ? (
            <LoadingState message="Traversing bounded knowledge graph subgraphs..." />
          ) : error ? (
            <div className="p-6 bg-rose-50 border border-rose-200 rounded-xl text-rose-800 text-xs">
              Graph traversal error: {error}
            </div>
          ) : (
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              {/* Canvas (2 spans) */}
              <div className="lg:col-span-2 bg-slate-950 rounded-xl border border-slate-800 p-6 relative overflow-hidden shadow-2xl h-[560px] flex flex-col justify-between select-none">
                {/* SVG Visual Canvas */}
                <div
                  style={{ transform: `scale(${zoomLevel})`, transition: 'transform 0.2s ease-out' }}
                  className="relative w-full h-full flex flex-wrap items-center justify-around p-6 gap-6 overflow-y-auto"
                >
                  {filteredNodes.length === 0 ? (
                    <div className="text-slate-500 text-xs italic m-auto">No nodes match your active filters.</div>
                  ) : (
                    filteredNodes.map((node) => {
                      const isSelected = selectedNode?.id === node.id;
                      const nodeColor = TYPE_COLORS[node.node_type || 'ENTITY'] || '#64748b';
                      const connectedEdges = graphData?.relationships.filter(
                        (r) => r.source_record_id === node.id || r.target_record_id === node.id
                      ) || [];

                      return (
                        <div
                          key={node.id}
                          onClick={() => {
                            setSelectedNode(node);
                            setSelectedEdge(null);
                          }}
                          style={{ borderColor: nodeColor }}
                          className={`group relative p-3 rounded-xl bg-slate-900/90 border-2 cursor-pointer transition-all hover:scale-105 shadow-lg min-w-[170px] max-w-[210px] ${
                            isSelected ? 'ring-4 ring-brand-400 scale-105 bg-slate-800' : 'hover:border-white'
                          }`}
                        >
                          <div className="flex items-center justify-between gap-1 mb-1.5">
                            <span
                              style={{ color: nodeColor }}
                              className="text-[10px] font-mono font-bold uppercase tracking-wider"
                            >
                              {node.node_type || 'NODE'}
                            </span>
                            <span className="w-2 h-2 rounded-full" style={{ backgroundColor: nodeColor }}></span>
                          </div>
                          <h5 className="text-xs font-semibold text-slate-100 line-clamp-2 leading-snug">
                            {node.title}
                          </h5>
                          <div className="mt-2 text-[10px] text-slate-400 flex items-center justify-between border-t border-slate-800 pt-1.5">
                            <span className="font-mono text-slate-400">{node.lifecycle_status}</span>
                            <span className="text-brand-400 font-mono text-[9px]">{connectedEdges.length} edges</span>
                          </div>
                        </div>
                      );
                    })
                  )}
                </div>

                {/* Canvas Status Footer */}
                <div className="flex items-center justify-between text-[11px] text-slate-400 font-mono border-t border-slate-800/80 pt-2.5">
                  <div className="flex items-center gap-3">
                    <span>Nodes: {filteredNodes.length}</span>
                    <span>Relationships: {graphData?.relationships.length || 0}</span>
                    <span>Zoom: {Math.round(zoomLevel * 100)}%</span>
                  </div>
                  <div className="flex items-center gap-4 text-[10px]">
                    <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-emerald-500"></span> Verified</span>
                    <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-amber-400"></span> Candidate</span>
                    <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-slate-400"></span> Superseded</span>
                  </div>
                </div>
              </div>

              {/* Inspector Panel (1 span) */}
              <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4 max-h-[560px] overflow-y-auto">
                {selectedEdge ? (
                  /* Edge / Evidence Inspector */
                  <div className="space-y-4 text-xs">
                    <div className="flex items-center justify-between border-b border-slate-100 pb-2">
                      <span className="font-bold text-slate-700 uppercase tracking-wider text-[11px]">Relationship Inspector</span>
                      <button
                        onClick={() => setSelectedEdge(null)}
                        className="text-slate-400 hover:text-slate-600 text-[11px]"
                      >
                        Back to Node
                      </button>
                    </div>

                    <div className="p-3 bg-brand-50/60 border border-brand-200 rounded-lg space-y-2">
                      <div className="flex items-center justify-between">
                        <span className="font-mono font-bold text-brand-800">{selectedEdge.relationship_type}</span>
                        <span
                          className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                            selectedEdge.verification_status === 'VERIFIED'
                              ? 'bg-emerald-100 text-emerald-800'
                              : selectedEdge.verification_status === 'SUPERSEDED'
                              ? 'bg-slate-200 text-slate-700'
                              : 'bg-amber-100 text-amber-800'
                          }`}
                        >
                          {selectedEdge.verification_status}
                        </span>
                      </div>
                      <div className="text-[11px] text-slate-600 flex items-center justify-between">
                        <span>
                          Confidence: <strong className="text-slate-900">{Math.round(selectedEdge.confidence_score * 100)}%</strong>
                        </span>
                        {selectedEdge.source_document_id && (
                          <span className="font-mono text-[10px] bg-white border border-brand-200 text-brand-800 px-1.5 py-0.5 rounded">
                            Doc: {selectedEdge.source_document_id}
                          </span>
                        )}
                      </div>
                      <div className="text-[10px] text-slate-500 font-mono bg-white/70 p-1.5 rounded border border-brand-100">
                        <span className="font-semibold text-slate-600">Why Connected:</span> {selectedEdge.source_record_id} → [{selectedEdge.relationship_type}] → {selectedEdge.target_record_id}
                      </div>
                    </div>

                    {/* Exact Supporting Quote */}
                    <div className="space-y-1.5">
                      <span className="font-bold text-slate-700 flex items-center gap-1">
                        <Quote className="w-3.5 h-3.5 text-brand-600" />
                        Exact Supporting Evidence Quote:
                      </span>
                      {selectedEdge.exact_quote ? (
                        <div className="p-3 bg-slate-50 border-l-4 border-brand-500 rounded-r-lg text-slate-700 italic text-[11px] leading-relaxed">
                          "{selectedEdge.exact_quote}"
                        </div>
                      ) : (
                        <p className="text-slate-400 italic">No supporting quote attached. Relationship is ungrounded.</p>
                      )}
                    </div>

                    {/* Temporal Validity */}
                    <div className="space-y-1.5 border-t border-slate-100 pt-3">
                      <span className="font-bold text-slate-700 flex items-center gap-1">
                        <Clock className="w-3.5 h-3.5 text-slate-500" />
                        Bitemporal Validity:
                      </span>
                      <div className="grid grid-cols-2 gap-2 text-[11px]">
                        <div className="p-2 bg-slate-50 rounded border border-slate-200">
                          <span className="text-slate-400 block text-[10px]">Valid From</span>
                          <span className="font-mono text-slate-800">
                            {selectedEdge.valid_from ? new Date(selectedEdge.valid_from).toLocaleDateString() : 'Historical'}
                          </span>
                        </div>
                        <div className="p-2 bg-slate-50 rounded border border-slate-200">
                          <span className="text-slate-400 block text-[10px]">Valid To</span>
                          <span className="font-mono text-slate-800">
                            {selectedEdge.valid_to ? new Date(selectedEdge.valid_to).toLocaleDateString() : 'Current (Active)'}
                          </span>
                        </div>
                      </div>
                    </div>

                    {/* Validation Reason */}
                    {selectedEdge.validation_reason && (
                      <div className="p-2.5 bg-slate-50 border border-slate-200 rounded text-[11px]">
                        <span className="text-slate-500 font-medium block mb-0.5">Validation Reason:</span>
                        <span className="text-slate-700">{selectedEdge.validation_reason}</span>
                      </div>
                    )}

                    {/* Action buttons */}
                    {selectedEdge.verification_status !== 'VERIFIED' && (
                      <div className="flex items-center gap-2 pt-2">
                        <button
                          onClick={() => handleVerify(selectedEdge.id)}
                          className="flex-1 py-1.5 bg-emerald-600 hover:bg-emerald-700 text-white rounded font-medium text-[11px] transition-colors"
                        >
                          Verify Relationship
                        </button>
                        <button
                          onClick={() => setDisputeModalRel(selectedEdge)}
                          className="py-1.5 px-3 bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 rounded font-medium text-[11px]"
                        >
                          Dispute
                        </button>
                      </div>
                    )}
                  </div>
                ) : selectedNode ? (
                  /* Node Inspector */
                  <div className="space-y-4 text-xs">
                    <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center justify-between border-b border-slate-100 pb-2">
                      <span>Node Inspector</span>
                      <span className="text-[10px] font-mono text-brand-600 font-semibold">{selectedNode.node_type}</span>
                    </h4>

                    <div>
                      <h5 className="text-sm font-bold text-slate-900 leading-snug">{selectedNode.title}</h5>
                      <div className="flex items-center gap-2 mt-2">
                        <ValidationBadge status={selectedNode.validation_status} size="sm" />
                        <span className="text-[11px] font-mono text-slate-500">{selectedNode.lifecycle_status}</span>
                      </div>
                    </div>

                    {selectedNode.description && (
                      <p className="text-slate-600 text-[11px] leading-relaxed bg-slate-50 p-2.5 rounded-lg border border-slate-200">
                        {selectedNode.description}
                      </p>
                    )}

                    {/* Connected Relationships */}
                    <div>
                      <span className="font-bold text-slate-700 block mb-2">Connected Relationships:</span>
                      {(!graphData?.relationships || graphData.relationships.length === 0) ? (
                        <p className="text-slate-400 italic">No direct edges loaded.</p>
                      ) : (
                        <div className="space-y-2 max-h-48 overflow-y-auto pr-1">
                          {graphData.relationships
                            .filter((r) => r.source_record_id === selectedNode.id || r.target_record_id === selectedNode.id)
                            .map((rel) => {
                              const isSource = rel.source_record_id === selectedNode.id;
                              return (
                                <div
                                  key={rel.id}
                                  onClick={() => setSelectedEdge(rel)}
                                  className="p-2.5 bg-slate-50 hover:bg-brand-50 border border-slate-200 hover:border-brand-300 rounded-lg cursor-pointer transition-all space-y-1"
                                >
                                  <div className="flex items-center justify-between">
                                    <span className="font-semibold text-brand-700 font-mono text-[11px]">
                                      {isSource ? `→ ${rel.relationship_type}` : `← ${rel.relationship_type}`}
                                    </span>
                                    <span className={`px-1.5 py-0.2 rounded text-[9px] font-bold ${
                                      rel.verification_status === 'VERIFIED'
                                        ? 'bg-emerald-100 text-emerald-800'
                                        : rel.verification_status === 'SUPERSEDED'
                                        ? 'bg-slate-200 text-slate-600'
                                        : 'bg-amber-100 text-amber-800'
                                    }`}>
                                      {rel.verification_status}
                                    </span>
                                  </div>
                                  {rel.exact_quote && (
                                    <p className="text-[10px] text-slate-500 line-clamp-1 italic">
                                      "{rel.exact_quote}"
                                    </p>
                                  )}
                                </div>
                              );
                            })}
                        </div>
                      )}
                    </div>

                    <div className="pt-2 flex items-center gap-2">
                      <button
                        onClick={() => handleCenterOnNode(selectedNode.id)}
                        className="flex-1 py-2 bg-brand-600 hover:bg-brand-700 text-white font-semibold rounded-lg text-xs shadow-sm transition-colors text-center flex items-center justify-center gap-1.5"
                      >
                        <Network className="w-3.5 h-3.5" />
                        Center Graph on Node
                      </button>
                    </div>
                  </div>
                ) : (
                  <p className="text-xs text-slate-400 italic py-8 text-center">
                    Select any node or edge in the graph canvas to inspect evidence provenance and attributes.
                  </p>
                )}
              </div>
            </div>
          )}
        </div>
      )}

      {/* TAB 2: MULTI-HOP PATH FINDER */}
      {activeTab === 'paths' && (
        <div className="space-y-6">
          <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm space-y-4">
            <h3 className="text-sm font-bold text-slate-900">Find Evidence-Backed Relationship Paths</h3>
            <p className="text-xs text-slate-500">
              Discover verified multi-hop relationship chains connecting two organizational entities with per-hop evidence.
            </p>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
              <div>
                <label className="font-semibold text-slate-700 block mb-1">Start Entity Node ID</label>
                <input
                  type="text"
                  value={pathStartNode}
                  onChange={(e) => setPathStartNode(e.target.value)}
                  placeholder="e.g. rec-demo-alex"
                  className="w-full p-2 bg-slate-50 border border-slate-200 rounded-lg text-slate-800 font-mono text-xs focus:outline-none"
                />
              </div>
              <div>
                <label className="font-semibold text-slate-700 block mb-1">Destination Entity Node ID</label>
                <input
                  type="text"
                  value={pathEndNode}
                  onChange={(e) => setPathEndNode(e.target.value)}
                  placeholder="e.g. rec-demo-prj-beta"
                  className="w-full p-2 bg-slate-50 border border-slate-200 rounded-lg text-slate-800 font-mono text-xs focus:outline-none"
                />
              </div>
              <div className="flex items-end">
                <button
                  onClick={handleSearchPaths}
                  disabled={pathLoading}
                  className="w-full py-2 bg-brand-600 hover:bg-brand-700 text-white font-semibold rounded-lg text-xs shadow-sm transition-colors flex items-center justify-center gap-2"
                >
                  <Search className="w-3.5 h-3.5" />
                  {pathLoading ? 'Searching...' : 'Trace Bounded Paths'}
                </button>
              </div>
            </div>
          </div>

          {pathResults && (
            <div className="space-y-4">
              <h4 className="text-xs font-bold text-slate-700 uppercase tracking-wider">
                Paths Discovered: {pathResults.total_paths_found}
              </h4>
              {pathResults.paths.length === 0 ? (
                <div className="p-6 bg-slate-50 border border-slate-200 rounded-xl text-slate-500 text-xs text-center italic">
                  No authorized relationship path connects these entities within {pathResults.search_depth} hops.
                </div>
              ) : (
                <div className="space-y-4">
                  {pathResults.paths.map((path, pIdx) => (
                    <div key={pIdx} className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm space-y-4">
                      <div className="flex items-center justify-between border-b border-slate-100 pb-2 text-xs">
                        <span className="font-bold text-brand-800">
                          Path #{pIdx + 1} ({path.path_length} hops)
                        </span>
                        <div className="flex items-center gap-2">
                          <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                            path.is_verified_path ? 'bg-emerald-100 text-emerald-800' : 'bg-amber-100 text-amber-800'
                          }`}>
                            {path.is_verified_path ? 'Fully Verified Path' : 'Candidate Hops'}
                          </span>
                          <span className="text-slate-500 font-mono text-[11px]">
                            Confidence: {Math.round(path.overall_confidence * 100)}%
                          </span>
                        </div>
                      </div>

                      {/* Hops */}
                      <div className="space-y-3">
                        {path.hops.map((hop, hIdx) => (
                          <div key={hIdx} className="p-3 bg-slate-50 border border-slate-200 rounded-lg text-xs space-y-2">
                            <div className="flex items-center justify-between font-semibold">
                              <span className="text-slate-900">{hop.source_node.title}</span>
                              <span className="px-2 py-0.5 bg-brand-100 text-brand-800 rounded font-mono text-[10px]">
                                {hop.relationship.relationship_type}
                              </span>
                              <span className="text-slate-900">{hop.target_node.title}</span>
                            </div>
                            <div className="text-[11px] text-slate-600 italic bg-white p-2 rounded border border-slate-100">
                              "{hop.evidence_summary}"
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* TAB 3: RELATIONSHIP REVIEW QUEUE */}
      {activeTab === 'review' && (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <p className="text-xs text-slate-500">
              Human review center for candidate AI extractions, conflicting assertions, and disputed edges.
            </p>
            <button
              onClick={loadReviewQueue}
              className="text-xs text-brand-600 hover:text-brand-800 font-medium"
            >
              Refresh Queue
            </button>
          </div>

          {reviewLoading ? (
            <LoadingState message="Loading relationship review queue..." />
          ) : reviewQueue.length === 0 ? (
            <div className="p-8 bg-white border border-slate-200 rounded-xl text-center text-xs text-slate-500 italic">
              All extracted relationships have been reviewed and validated.
            </div>
          ) : (
            <div className="space-y-3">
              {reviewQueue.map((item, idx) => (
                <div key={idx} className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm space-y-3 text-xs">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-slate-900">{item.source_node?.title || 'Unknown Subject'}</span>
                      <span className="px-2 py-0.5 bg-brand-50 text-brand-700 font-mono font-bold rounded text-[11px] border border-brand-200">
                        {item.relationship.relationship_type}
                      </span>
                      <span className="font-bold text-slate-900">{item.target_node?.title || 'Unknown Object'}</span>
                    </div>
                    <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-amber-100 text-amber-800">
                      {item.relationship.verification_status}
                    </span>
                  </div>

                  {item.relationship.exact_quote && (
                    <div className="p-2.5 bg-slate-50 border-l-4 border-amber-400 rounded-r text-[11px] italic text-slate-700">
                      "{item.relationship.exact_quote}"
                    </div>
                  )}

                  <div className="p-2 bg-orange-50 border border-orange-200 rounded text-[11px] text-orange-900">
                    <span className="font-semibold">Review Flag:</span> {item.flag_reason}
                  </div>

                  <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-100">
                    <button
                      onClick={() => handleVerify(item.relationship.id)}
                      className="px-3 py-1.5 bg-emerald-600 hover:bg-emerald-700 text-white rounded font-medium text-xs transition-colors"
                    >
                      Verify Edge
                    </button>
                    <button
                      onClick={() => setDisputeModalRel(item.relationship)}
                      className="px-3 py-1.5 bg-amber-50 hover:bg-amber-100 text-amber-800 border border-amber-200 rounded font-medium text-xs"
                    >
                      Mark Disputed
                    </button>
                    <button
                      onClick={() => handleReject(item.relationship.id)}
                      className="px-3 py-1.5 bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 rounded font-medium text-xs"
                    >
                      Reject
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* TAB 4: GRAPH INTEGRITY DASHBOARD */}
      {activeTab === 'integrity' && (
        <div className="space-y-6">
          {integrityLoading ? (
            <LoadingState message="Evaluating structural, evidence, semantic and temporal integrity..." />
          ) : integrityReport ? (
            <div className="space-y-6">
              {/* Score and Metrics Overview */}
              <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
                <div className="p-5 bg-gradient-to-br from-slate-900 to-slate-800 rounded-xl text-white shadow-sm flex flex-col justify-between">
                  <span className="text-xs text-slate-400 font-medium">Graph Integrity Score</span>
                  <div className="text-3xl font-bold font-mono text-emerald-400 my-2">
                    {integrityReport.overall_integrity_score}%
                  </div>
                  <span className="text-[11px] text-slate-300">
                    {integrityReport.overall_integrity_score > 90 ? 'High Graph Trust' : 'Requires Attention'}
                  </span>
                </div>

                <div className="p-4 bg-white border border-slate-200 rounded-xl shadow-sm">
                  <span className="text-xs text-slate-500 font-medium block mb-1">Total Relationships</span>
                  <div className="text-2xl font-bold text-slate-900">{integrityReport.total_relationships}</div>
                  <span className="text-[11px] text-emerald-600 font-medium">
                    {integrityReport.verified_count} Verified with Evidence
                  </span>
                </div>

                <div className="p-4 bg-white border border-slate-200 rounded-xl shadow-sm">
                  <span className="text-xs text-slate-500 font-medium block mb-1">Superseded (Historical)</span>
                  <div className="text-2xl font-bold text-slate-900">{integrityReport.superseded_count}</div>
                  <span className="text-[11px] text-slate-500 font-medium">Preserved bitemporally</span>
                </div>

                <div className="p-4 bg-white border border-slate-200 rounded-xl shadow-sm">
                  <span className="text-xs text-slate-500 font-medium block mb-1">Integrity Findings</span>
                  <div className="text-2xl font-bold text-rose-600">{integrityReport.issues.length}</div>
                  <span className="text-[11px] text-rose-500 font-medium">Actionable anomalies</span>
                </div>
              </div>

              {/* Issues List */}
              <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4">
                <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700">
                  Detected Integrity Issues & Remediations
                </h4>
                {integrityReport.issues.length === 0 ? (
                  <div className="p-6 bg-emerald-50 border border-emerald-200 rounded-xl text-emerald-800 text-xs text-center font-medium">
                    No structural, semantic, temporal, or evidence integrity issues detected!
                  </div>
                ) : (
                  <div className="space-y-3">
                    {integrityReport.issues.map((iss) => (
                      <div key={iss.id} className="p-3.5 bg-slate-50 border border-slate-200 rounded-lg text-xs space-y-1.5">
                        <div className="flex items-center justify-between">
                          <span className="font-bold text-slate-900 flex items-center gap-1.5">
                            <AlertTriangle className="w-3.5 h-3.5 text-amber-600" />
                            {iss.issue_type}
                          </span>
                          <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                            iss.severity === 'CRITICAL' ? 'bg-rose-100 text-rose-800' : 'bg-amber-100 text-amber-800'
                          }`}>
                            {iss.severity}
                          </span>
                        </div>
                        <p className="text-slate-700 text-[11px]">{iss.description}</p>
                        <div className="text-[11px] text-brand-700 bg-brand-50/60 p-2 rounded border border-brand-100">
                          <span className="font-semibold">Remediation:</span> {iss.suggested_remediation}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          ) : null}
        </div>
      )}

      {/* Dispute Modal */}
      {disputeModalRel && (
        <div className="fixed inset-0 bg-slate-900/50 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl max-w-md w-full p-6 shadow-xl space-y-4 text-xs">
            <h3 className="text-sm font-bold text-slate-900">Dispute Relationship</h3>
            <p className="text-slate-500">
              Provide an organizational justification for why this relationship is contested or contradicted.
            </p>
            <textarea
              rows={3}
              value={disputeReasonInput}
              onChange={(e) => setDisputeReasonInput(e.target.value)}
              placeholder="e.g. Later executive memo contradicts sole ownership..."
              className="w-full p-2.5 bg-slate-50 border border-slate-200 rounded-lg text-slate-800 focus:outline-none"
            />
            <div className="flex items-center justify-end gap-2 pt-2">
              <button
                onClick={() => setDisputeModalRel(null)}
                className="px-3 py-1.5 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded font-medium"
              >
                Cancel
              </button>
              <button
                onClick={handleDispute}
                disabled={!disputeReasonInput.trim()}
                className="px-4 py-1.5 bg-rose-600 hover:bg-rose-700 text-white rounded font-medium disabled:opacity-50"
              >
                Submit Dispute
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
