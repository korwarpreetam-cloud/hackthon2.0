import React, { useState, useEffect } from 'react';
import { api } from '../services/api';
import { KnowledgeGraphViewDTO, GraphNodeDTO, GraphEdgeDTO } from '../types';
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
  const [graphData, setGraphData] = useState<KnowledgeGraphViewDTO | null>(null);
  const [selectedNode, setSelectedNode] = useState<GraphNodeDTO | null>(null);
  const [rootNodeId, setRootNodeId] = useState<string>('rec-apollo-dec');
  const [maxDepth, setMaxDepth] = useState<number>(2);
  const [filterType, setFilterType] = useState<string>('ALL');
  const [searchTerm, setSearchTerm] = useState<string>('');
  const [zoomLevel, setZoomLevel] = useState<number>(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    loadGraph();
  }, [rootNodeId, maxDepth]);

  const loadGraph = async () => {
    setLoading(true);
    setError(null);
    try {
      // First try rootNodeId, if not found, list records to find any valid record id
      let targetId = rootNodeId;
      try {
        const data = await api.getKnowledgeGraph(targetId, maxDepth);
        setGraphData(data);
        if (data.nodes.length > 0) setSelectedNode(data.nodes[0]);
      } catch (err: any) {
        // Fallback to first available record
        const recs = await api.listRecords({ limit: 1 });
        if (recs.length > 0) {
          targetId = recs[0].id;
          setRootNodeId(targetId);
          const data = await api.getKnowledgeGraph(targetId, maxDepth);
          setGraphData(data);
          if (data.nodes.length > 0) setSelectedNode(data.nodes[0]);
        } else {
          throw err;
        }
      }
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const filteredNodes = graphData?.nodes.filter((n) => {
    const matchesType = filterType === 'ALL' || n.record_type === filterType;
    const matchesSearch = !searchTerm || n.title.toLowerCase().includes(searchTerm.toLowerCase());
    return matchesType && matchesSearch;
  }) || [];

  return (
    <div className="space-y-6 max-w-7xl mx-auto pb-12">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900 tracking-tight">Interactive Knowledge Graph</h2>
          <p className="text-xs text-slate-500 mt-1">
            Traverse interconnected organizational decisions, claims, projects, events, and evidence relationships.
          </p>
        </div>

        {/* Graph Controls Toolbar */}
        <div className="flex items-center gap-3">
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

          <div className="flex items-center gap-2 bg-white border border-slate-300 rounded-lg px-3 py-1.5 shadow-sm text-xs">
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
        </div>
      </div>

      {/* Filter and Search Bar */}
      <div className="flex flex-wrap items-center gap-3 bg-white p-3 rounded-xl border border-slate-200 text-xs shadow-sm">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
          <input
            type="text"
            placeholder="Search nodes in graph..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            className="w-full pl-8 pr-3 py-1.5 bg-slate-50 border border-slate-200 rounded-lg text-slate-700 placeholder:text-slate-400 focus:outline-none"
          />
        </div>

        <select
          value={filterType}
          onChange={(e) => setFilterType(e.target.value)}
          className="bg-slate-50 border border-slate-200 rounded-lg px-3 py-1.5 text-slate-700 focus:outline-none"
        >
          <option value="ALL">All Entity Types</option>
          <option value="DECISION">Decisions</option>
          <option value="CLAIM">Claims</option>
          <option value="EVENT">Events</option>
          <option value="ENTITY">Entities</option>
        </select>

        <div className="flex items-center gap-3 text-[11px] text-slate-500 ml-auto font-medium">
          <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-purple-600"></span> Decision</span>
          <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-blue-600"></span> Claim</span>
          <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-amber-600"></span> Event</span>
          <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-emerald-600"></span> Entity</span>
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
          {/* Main Visual Canvas (2 spans) */}
          <div className="lg:col-span-2 bg-slate-900 rounded-xl border border-slate-800 p-6 relative overflow-hidden shadow-inner h-[550px] flex items-center justify-center select-none">
            {/* SVG Visual Graph */}
            <div
              style={{ transform: `scale(${zoomLevel})`, transition: 'transform 0.2s ease-out' }}
              className="relative w-full h-full flex items-center justify-center"
            >
              {filteredNodes.length === 0 ? (
                <div className="text-slate-500 text-xs italic">No nodes match your active filters.</div>
              ) : (
                <div className="relative w-full h-full flex flex-wrap items-center justify-around p-8 gap-8">
                  {filteredNodes.map((node, idx) => {
                    const isSelected = selectedNode?.id === node.id;
                    const nodeColor = TYPE_COLORS[node.record_type] || '#64748b';
                    return (
                      <div
                        key={node.id}
                        onClick={() => setSelectedNode(node)}
                        style={{ borderColor: nodeColor }}
                        className={`group relative p-3 rounded-xl bg-slate-800/90 border-2 cursor-pointer transition-all hover:scale-105 shadow-md max-w-[200px] ${
                          isSelected ? 'ring-4 ring-brand-400 scale-105 bg-slate-800' : 'hover:border-white'
                        }`}
                      >
                        <div className="flex items-center justify-between gap-1 mb-1">
                          <span
                            style={{ color: nodeColor }}
                            className="text-[10px] font-mono font-bold uppercase"
                          >
                            {node.record_type}
                          </span>
                          <span className="w-2 h-2 rounded-full" style={{ backgroundColor: nodeColor }}></span>
                        </div>
                        <h5 className="text-xs font-semibold text-slate-100 line-clamp-2 leading-tight">
                          {node.title}
                        </h5>
                        <div className="mt-2 text-[10px] text-slate-400 flex justify-between">
                          <span>{node.lifecycle_status}</span>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>

            {/* Canvas overlay badge */}
            <div className="absolute bottom-3 left-3 px-2.5 py-1 bg-slate-800/80 backdrop-blur-sm rounded-md text-[10px] text-slate-400 font-mono border border-slate-700">
              Nodes: {filteredNodes.length} • Edges: {graphData?.edges.length || 0} • Zoom: {Math.round(zoomLevel * 100)}%
            </div>
          </div>

          {/* Right Column: Node Details Inspector (1 span) */}
          <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4">
            <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center justify-between border-b border-slate-100 pb-2">
              <span>Node Inspector</span>
              {selectedNode && (
                <span className="text-[10px] font-mono font-normal text-slate-400">{selectedNode.record_type}</span>
              )}
            </h4>

            {selectedNode ? (
              <div className="space-y-4 text-xs">
                <div>
                  <h5 className="text-sm font-bold text-slate-900 leading-snug">{selectedNode.title}</h5>
                  <div className="flex items-center gap-2 mt-2">
                    <ValidationBadge status={selectedNode.validation_status} size="sm" />
                    <span className="text-[11px] font-mono text-slate-500">{selectedNode.lifecycle_status}</span>
                  </div>
                </div>

                <div className="p-3 bg-slate-50 border border-slate-200 rounded-lg space-y-1">
                  <span className="text-slate-500 block text-[11px]">Knowledge Record ID</span>
                  <span className="font-mono text-slate-800 break-all">{selectedNode.id}</span>
                </div>

                {/* Graph Edges / Relationships */}
                <div>
                  <span className="font-bold text-slate-700 block mb-2">Connected Relationships:</span>
                  {(!graphData?.edges || graphData.edges.length === 0) ? (
                    <p className="text-slate-400 italic">No direct edges for this node.</p>
                  ) : (
                    <div className="space-y-1.5 max-h-48 overflow-y-auto pr-1">
                      {graphData.edges
                        .filter((e) => e.source_record_id === selectedNode.id || e.target_record_id === selectedNode.id)
                        .map((edge, idx) => (
                          <div key={idx} className="p-2 bg-slate-50 border border-slate-200 rounded text-[11px] flex justify-between items-center">
                            <span className="font-semibold text-brand-700 font-mono">{edge.relationship_type}</span>
                            <span className="text-slate-400">Confidence: {Math.round(edge.confidence * 100)}%</span>
                          </div>
                        ))}
                    </div>
                  )}
                </div>

                <div className="pt-2">
                  <button
                    onClick={() => {
                      setRootNodeId(selectedNode.id);
                    }}
                    className="w-full py-2 bg-brand-600 hover:bg-brand-700 text-white font-semibold rounded-lg text-xs shadow-sm transition-colors text-center"
                  >
                    Set as Root & Traverse Neighbors
                  </button>
                </div>
              </div>
            ) : (
              <p className="text-xs text-slate-400 italic py-8 text-center">
                Click any node in the graph canvas to inspect its relationships and validation status.
              </p>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
