import {
  OverviewDashboardResponse,
  NotificationDTO,
  ChatConversationDTO,
  ChatMessageDTO,
  IntelligenceResponseDTO,
  KnowledgeRecordDTO,
  KnowledgeGraphViewDTO,
  DecisionIntelligenceDTO,
  ProjectIntelligenceDTO,
  OrganizationalEntityDTO,
  IntelligenceSearchRequest,
  IntelligenceSearchResponse,
  SearchFilterOptionsDTO,
  SearchSuggestionsResponse,
  SavedSearchDTO,
  SearchResultItemDTO,
  DecisionListItemDTO,
  DecisionDetailResponseDTO,
  DecisionDashboardMetricsDTO,
  DecisionHistoryItemDTO,
  DecisionEvidenceItemDTO,
  DecisionComparisonResponseDTO,
  TemporalFactDTO,
  BitemporalQueryResponse,
  HistoricalComparisonResponse,
  EntityHistoricalStateDTO,
  TimelineEventDTO,
  TemporalValidationReportDTO,
  HistoricalAnswerDTO,
  GraphExploreResponse,
  GraphPathsResponse,
  GraphIntegrityReportDTO,
  RelationshipReviewQueueItem,
  RelationshipDTO,
  GraphNodeDTO,
} from '../types';

const API_BASE = '/api/v1';

class ApiClient {
  private role: string = 'developer';
  private userId: string = 'dev_user';
  private token: string | null = null;

  setAuth(role: string, userId: string = 'dev_user', token: string | null = null) {
    this.role = role;
    this.userId = userId;
    this.token = token;
  }

  getRole(): string {
    return this.role;
  }

  getUserId(): string {
    return this.userId;
  }

  private getHeaders(): HeadersInit {
    const headers: Record<string, string> = {
      'Content-Type': 'application/json',
      'X-User-Role': this.role,
      'X-User-Id': this.userId,
    };
    if (this.token && this.token !== 'dev_token') {
      headers['Authorization'] = `Bearer ${this.token}`;
    }
    return headers;
  }

  private async request<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
    const url = `${API_BASE}${endpoint}`;
    const headers = {
      ...this.getHeaders(),
      ...(options.headers || {}),
    };

    const res = await fetch(url, { ...options, headers });
    if (!res.ok) {
      let errDetail = res.statusText;
      try {
        const body = await res.json();
        if (body.detail) errDetail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail);
      } catch (_) {}
      throw new Error(`[HTTP ${res.status}] ${errDetail}`);
    }
    return res.json();
  }

  // --- Authentication & Identity ---
  async login(username: string, password: string): Promise<any> {
    const res = await fetch(`${API_BASE}/security/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password }),
    });
    if (!res.ok) {
      let errDetail = res.statusText;
      try {
        const body = await res.json();
        if (body.detail) errDetail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail);
      } catch (_) {}
      throw new Error(errDetail);
    }
    return res.json();
  }

  async getCurrentUser(): Promise<any> {
    return this.request('/security/me');
  }

  // --- Projects & Project Resources ---
  async getProjects(): Promise<{ items: any[]; total: number }> {
    const res = await this.request<any>('/context/projects');
    if (Array.isArray(res)) {
      return { items: res, total: res.length };
    }
    return res && res.items ? res : { items: [], total: 0 };
  }

  async getProjectDocuments(projectId: string): Promise<{ project_id: string; documents: any[]; total: number }> {
    const res = await this.request<any>(`/context/projects/${projectId}/documents`);
    if (Array.isArray(res)) {
      return { project_id: projectId, documents: res, total: res.length };
    }
    return res;
  }

  async getProjectDecisions(projectId: string): Promise<any[]> {
    const res = await this.request<any>(`/context/projects/${projectId}/decisions`);
    if (Array.isArray(res)) {
      return res;
    }
    return res && res.items ? res.items : [];
  }

  async createProject(data: {
    project_code: string;
    canonical_name?: string;
    name?: string;
    description?: string;
    department?: string;
    status?: string;
  }): Promise<any> {
    const payload = {
      project_code: data.project_code,
      canonical_name: data.canonical_name || data.name || data.project_code,
      description: data.description,
      department: data.department,
      status: data.status || 'ACTIVE',
    };
    return this.request('/context/projects', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  async uploadProjectResource(formData: FormData): Promise<any> {
    const url = `${API_BASE}/ingestion/upload`;
    const headers: Record<string, string> = {};
    if (this.token && this.token !== 'dev_token') {
      headers['Authorization'] = `Bearer ${this.token}`;
    } else {
      headers['X-User-Role'] = this.role;
      headers['X-User-Id'] = this.userId;
    }
    const res = await fetch(url, {
      method: 'POST',
      headers,
      body: formData,
    });
    if (!res.ok) {
      let errDetail = res.statusText;
      try {
        const body = await res.json();
        if (body.detail) errDetail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail);
      } catch (_) {}
      throw new Error(`[HTTP ${res.status}] ${errDetail}`);
    }
    return res.json();
  }

  // --- Layer 8 Product Endpoints ---
  async getOverview(): Promise<OverviewDashboardResponse> {
    return this.request<OverviewDashboardResponse>('/product/overview');
  }

  async getNotifications(): Promise<NotificationDTO[]> {
    return this.request<NotificationDTO[]>('/product/notifications');
  }

  async markNotificationRead(id: string): Promise<any> {
    return this.request(`/product/notifications/${id}/read`, { method: 'POST' });
  }

  async listChatConversations(): Promise<ChatConversationDTO[]> {
    return this.request<ChatConversationDTO[]>('/product/chat/conversations');
  }

  async createChatConversation(title: string): Promise<ChatConversationDTO> {
    return this.request<ChatConversationDTO>('/product/chat/conversations', {
      method: 'POST',
      body: JSON.stringify({ title }),
    });
  }

  async getChatConversation(id: string): Promise<ChatConversationDTO> {
    return this.request<ChatConversationDTO>(`/product/chat/conversations/${id}`);
  }

  async sendChatMessage(conversationId: string, content: string): Promise<ChatMessageDTO> {
    return this.request<ChatMessageDTO>(`/product/chat/conversations/${conversationId}/messages`, {
      method: 'POST',
      body: JSON.stringify({ content }),
    });
  }

  // --- Layer 7 Intelligence Services ---
  async executeIntelligenceQuery(queryText: string, projectId?: string, asOfDate?: string): Promise<IntelligenceResponseDTO> {
    return this.request<IntelligenceResponseDTO>('/intelligence/query', {
      method: 'POST',
      body: JSON.stringify({
        query_text: queryText,
        project_id: projectId,
        as_of_date: asOfDate,
      }),
    });
  }

  async getDecisionIntelligence(id: string): Promise<DecisionIntelligenceDTO> {
    return this.request<DecisionIntelligenceDTO>(`/intelligence/decisions/${id}`);
  }

  async getProjectIntelligence(id: string): Promise<ProjectIntelligenceDTO> {
    return this.request<ProjectIntelligenceDTO>(`/intelligence/projects/${id}`);
  }

  async getOrganizationalIntelligence(id: string): Promise<OrganizationalEntityDTO> {
    return this.request<OrganizationalEntityDTO>(`/intelligence/organization/entities/${id}`);
  }

  async analyzeImpact(rootId: string, maxDepth: number = 2): Promise<any> {
    return this.request(`/intelligence/impact/analyze?root_identifier=${encodeURIComponent(rootId)}&max_depth=${maxDepth}`, {
      method: 'POST',
    });
  }

  async discoverKnowledge(): Promise<any> {
    return this.request('/intelligence/discover');
  }

  // --- Layer 6 Knowledge Store ---
  async listRecords(params: {
    record_type?: string;
    project_id?: string;
    lifecycle_status?: string;
    validation_status?: string;
    limit?: number;
    offset?: number;
  } = {}): Promise<KnowledgeRecordDTO[]> {
    const query = new URLSearchParams();
    if (params.record_type) query.set('record_type', params.record_type);
    if (params.project_id) query.set('project_id', params.project_id);
    if (params.lifecycle_status) query.set('lifecycle_status', params.lifecycle_status);
    if (params.validation_status) query.set('validation_status', params.validation_status);
    if (params.limit) query.set('limit', String(params.limit));
    if (params.offset) query.set('offset', String(params.offset));
    return this.request<KnowledgeRecordDTO[]>(`/knowledge-store/records?${query.toString()}`);
  }

  async getRecord(id: string): Promise<KnowledgeRecordDTO> {
    return this.request<KnowledgeRecordDTO>(`/knowledge-store/records/${id}`);
  }

  async getRecordHistory(id: string): Promise<any[]> {
    return this.request<any[]>(`/knowledge-store/records/${id}/history`);
  }

  async getRecordProvenance(id: string): Promise<any[]> {
    return this.request<any[]>(`/knowledge-store/records/${id}/provenance`);
  }

  async getDecisionTimeline(id: string): Promise<any[]> {
    return this.request<any[]>(`/knowledge-store/decisions/${id}/timeline`);
  }

  async getKnowledgeGraph(nodeId: string, maxDepth: number = 2): Promise<KnowledgeGraphViewDTO> {
    return this.request<KnowledgeGraphViewDTO>(`/knowledge-store/graph/${nodeId}?max_depth=${maxDepth}`);
  }

  // --- Feature 05 Knowledge Graph Integrity & Evidence-Backed Relationships ---
  async getGraphExplore(
    nodeId?: string,
    depth: number = 2,
    relType?: string,
    verificationStatus?: string,
    projectId?: string
  ): Promise<GraphExploreResponse> {
    const params = new URLSearchParams();
    if (nodeId) params.set('node_id', nodeId);
    if (projectId) params.set('project_id', projectId);
    params.set('depth', depth.toString());
    if (relType && relType !== 'ALL') params.set('relationship_type', relType);
    if (verificationStatus && verificationStatus !== 'ALL') params.set('verification_status', verificationStatus);
    return this.request<GraphExploreResponse>(`/graph/explore?${params.toString()}`);
  }

  async getGraphPaths(startNodeId: string, endNodeId: string, maxDepth: number = 4): Promise<GraphPathsResponse> {
    const params = new URLSearchParams({
      start_node_id: startNodeId,
      end_node_id: endNodeId,
      max_depth: maxDepth.toString(),
    });
    return this.request<GraphPathsResponse>(`/graph/paths?${params.toString()}`);
  }

  async getGraphIntegrity(): Promise<GraphIntegrityReportDTO> {
    return this.request<GraphIntegrityReportDTO>('/graph/integrity');
  }

  async getGraphReviewQueue(): Promise<RelationshipReviewQueueItem[]> {
    return this.request<RelationshipReviewQueueItem[]>('/graph/review-queue');
  }

  async verifyGraphRelationship(relId: string, notes?: string): Promise<RelationshipDTO> {
    return this.request<RelationshipDTO>(`/graph/relationships/${relId}/verify`, {
      method: 'POST',
      body: JSON.stringify({ notes }),
    });
  }

  async rejectGraphRelationship(relId: string, notes?: string): Promise<RelationshipDTO> {
    return this.request<RelationshipDTO>(`/graph/relationships/${relId}/reject`, {
      method: 'POST',
      body: JSON.stringify({ notes }),
    });
  }

  async disputeGraphRelationship(relId: string, disputeReason: string, notes?: string): Promise<RelationshipDTO> {
    return this.request<RelationshipDTO>(`/graph/relationships/${relId}/dispute`, {
      method: 'POST',
      body: JSON.stringify({ dispute_reason: disputeReason, notes }),
    });
  }

  async seedGraphDemo(): Promise<any> {
    return this.request<any>('/graph/seed-demo', {
      method: 'POST',
    });
  }

  async getGraphEntity(entityId: string): Promise<GraphNodeDTO> {
    return this.request<GraphNodeDTO>(`/graph/entities/${entityId}`);
  }

  async getGraphRelationship(relId: string): Promise<RelationshipDTO> {
    return this.request<RelationshipDTO>(`/graph/relationships/${relId}`);
  }

  // --- Layer 5 Validation & Review Tasks ---
  async listReviewTasks(status?: string, priority?: string): Promise<any[]> {
    const query = new URLSearchParams();
    if (status) query.set('status', status);
    if (priority) query.set('priority', priority);
    return this.request<any[]>(`/validation/review-queue?${query.toString()}`);
  }

  async assignReviewTask(reviewId: string, reviewerId: string): Promise<any> {
    return this.request(`/validation/review/${reviewId}/assign`, {
      method: 'POST',
      body: JSON.stringify({ reviewer_id: reviewerId }),
    });
  }

  async resolveReviewTask(reviewId: string, decision: string, comments?: string): Promise<any> {
    return this.request(`/validation/review/${reviewId}/resolve`, {
      method: 'POST',
      body: JSON.stringify({ resolution_decision: decision, comments }),
    });
  }

  async listEvidenceVerifications(status?: string): Promise<any[]> {
    const query = new URLSearchParams();
    if (status) query.set('verification_status', status);
    return this.request<any[]>(`/validation/evidence?${query.toString()}`);
  }

  async listContradictions(): Promise<any[]> {
    return this.request<any[]>('/validation/conflicts');
  }

  // --- Feature 01: Intelligence Search Endpoints ---
  async executeIntelligenceSearch(req: IntelligenceSearchRequest): Promise<IntelligenceSearchResponse> {
    return this.request<IntelligenceSearchResponse>('/intelligence/search', {
      method: 'POST',
      body: JSON.stringify(req),
    });
  }

  async getSearchFilterOptions(): Promise<SearchFilterOptionsDTO> {
    return this.request<SearchFilterOptionsDTO>('/intelligence/search/filters');
  }

  async getSearchSuggestions(q: string): Promise<SearchSuggestionsResponse> {
    return this.request<SearchSuggestionsResponse>(`/intelligence/search/suggestions?q=${encodeURIComponent(q)}`);
  }

  async listSavedSearches(): Promise<SavedSearchDTO[]> {
    return this.request<SavedSearchDTO[]>('/intelligence/search/saved');
  }

  async createSavedSearch(payload: {
    name: string;
    query_text: string;
    search_mode?: string;
    filters?: any;
    sharing_scope?: string;
  }): Promise<SavedSearchDTO> {
    return this.request<SavedSearchDTO>('/intelligence/search/saved', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  async getSavedSearch(id: string): Promise<SavedSearchDTO> {
    return this.request<SavedSearchDTO>(`/intelligence/search/saved/${id}`);
  }

  async deleteSavedSearch(id: string): Promise<any> {
    return this.request(`/intelligence/search/saved/${id}`, { method: 'DELETE' });
  }

  async getSearchResultDetails(id: string): Promise<SearchResultItemDTO> {
    return this.request<SearchResultItemDTO>(`/intelligence/search/results/${encodeURIComponent(id)}`);
  }

  // --- Layer 1 Document Ingestion ---
  async listDocuments(): Promise<any[]> {
    return this.request<any[]>('/documents/');
  }

  async getDocumentMetadata(docId: string): Promise<any> {
    return this.request<any>(`/documents/${docId}`);
  }

  async getDocumentChunks(docId: string): Promise<any[]> {
    return this.request<any[]>(`/documents/${docId}/chunks`);
  }

  // --- Feature 02: Decision Authority & Lifecycle ---
  async listDecisions(params?: {
    status?: string;
    authority_status?: string;
    project_id?: string;
    department?: string;
    requires_human_review?: boolean;
    search?: string;
    skip?: number;
    limit?: number;
  }): Promise<DecisionListItemDTO[]> {
    const query = new URLSearchParams();
    if (params) {
      if (params.status) query.set('status', params.status);
      if (params.authority_status) query.set('authority_status', params.authority_status);
      if (params.project_id) query.set('project_id', params.project_id);
      if (params.department) query.set('department', params.department);
      if (params.requires_human_review !== undefined) query.set('requires_human_review', String(params.requires_human_review));
      if (params.search) query.set('search', params.search);
      if (params.skip !== undefined) query.set('skip', String(params.skip));
      if (params.limit !== undefined) query.set('limit', String(params.limit));
    }
    return this.request<DecisionListItemDTO[]>(`/decisions?${query.toString()}`);
  }

  async getDecisionDetail(id: string): Promise<DecisionDetailResponseDTO> {
    return this.request<DecisionDetailResponseDTO>(`/decisions/${id}`);
  }

  async compareDecisions(ids: string[]): Promise<DecisionComparisonResponseDTO> {
    const params = new URLSearchParams();
    ids.forEach((id) => params.append('ids', id));
    return this.request<DecisionComparisonResponseDTO>(`/decisions/compare?${params.toString()}`);
  }

  async getDecisionMetrics(): Promise<DecisionDashboardMetricsDTO> {
    return this.request<DecisionDashboardMetricsDTO>('/decisions/metrics');
  }

  async getDecisionHistory(id: string): Promise<DecisionHistoryItemDTO[]> {
    return this.request<DecisionHistoryItemDTO[]>(`/decisions/${id}/history`);
  }

  async getDecisionEvidence(id: string): Promise<DecisionEvidenceItemDTO[]> {
    return this.request<DecisionEvidenceItemDTO[]>(`/decisions/${id}/evidence`);
  }

  async getRelatedDecisions(id: string): Promise<{
    superseded_by?: DecisionListItemDTO | null;
    supersedes?: DecisionListItemDTO[];
    same_project?: DecisionListItemDTO[];
  }> {
    return this.request<any>(`/decisions/${id}/related`);
  }

  async transitionDecision(
    id: string,
    payload: {
      target_status: string;
      reason: string;
      actor_id: string;
      evidence_id?: string;
      source_document_id?: string;
      approved_amount?: number;
      currency?: string;
      conditions?: string[];
      metadata?: Record<string, any>;
    }
  ): Promise<DecisionDetailResponseDTO> {
    return this.request<DecisionDetailResponseDTO>(`/decisions/${id}/transition`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  async reviewDecision(
    id: string,
    payload: {
      action: 'CONFIRM' | 'REJECT' | 'MARK_UNKNOWN' | 'RESOLVE_CONFLICT';
      reason: string;
      reviewer_id: string;
      target_status?: string;
      resolution_notes?: string;
      override_authority?: boolean;
    }
  ): Promise<DecisionDetailResponseDTO> {
    return this.request<DecisionDetailResponseDTO>(`/decisions/${id}/review`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  async createDecision(payload: any): Promise<DecisionDetailResponseDTO> {
    return this.request<DecisionDetailResponseDTO>('/decisions', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  // --- Feature 03: Temporal Knowledge and Historical Reconstruction ---
  async getHistory(params: {
    valid_at?: string;
    known_at?: string;
    subject_entity_id?: string;
    subject_type?: string;
    predicate?: string;
    limit?: number;
    offset?: number;
  } = {}): Promise<BitemporalQueryResponse> {
    const sp = new URLSearchParams();
    if (params.valid_at) sp.append('valid_at', params.valid_at);
    if (params.known_at) sp.append('known_at', params.known_at);
    if (params.subject_entity_id) sp.append('subject_entity_id', params.subject_entity_id);
    if (params.subject_type) sp.append('subject_type', params.subject_type);
    if (params.predicate) sp.append('predicate', params.predicate);
    if (params.limit) sp.append('limit', params.limit.toString());
    if (params.offset) sp.append('offset', params.offset.toString());
    const qs = sp.toString() ? `?${sp.toString()}` : '';
    return this.request<BitemporalQueryResponse>(`/history${qs}`);
  }

  async compareHistoricalDates(
    dateA: string,
    dateB: string,
    mode: 'VALID_TIME' | 'TRANSACTION_TIME' | 'BITEMPORAL' = 'VALID_TIME',
    knownAt?: string,
    subjectEntityId?: string
  ): Promise<HistoricalComparisonResponse> {
    const sp = new URLSearchParams({
      date_a: dateA,
      date_b: dateB,
      mode: mode,
    });
    if (knownAt) sp.append('known_at', knownAt);
    if (subjectEntityId) sp.append('subject_entity_id', subjectEntityId);
    return this.request<HistoricalComparisonResponse>(`/history/compare?${sp.toString()}`);
  }

  async getEntityHistoricalState(
    entityId: string,
    validAt?: string,
    knownAt?: string
  ): Promise<EntityHistoricalStateDTO> {
    const sp = new URLSearchParams();
    if (validAt) sp.append('valid_at', validAt);
    if (knownAt) sp.append('known_at', knownAt);
    const qs = sp.toString() ? `?${sp.toString()}` : '';
    return this.request<EntityHistoricalStateDTO>(`/history/entities/${entityId}${qs}`);
  }

  async getEntityTimeline(entityId: string): Promise<TimelineEventDTO[]> {
    return this.request<TimelineEventDTO[]>(`/history/entities/${entityId}/changes`);
  }

  async validateTemporalConsistency(subjectEntityId?: string): Promise<TemporalValidationReportDTO> {
    const qs = subjectEntityId ? `?subject_entity_id=${encodeURIComponent(subjectEntityId)}` : '';
    return this.request<TemporalValidationReportDTO>(`/history/validate${qs}`);
  }

  async seedDemoHistory(): Promise<{ status: string; project_id: string; facts_seeded: number }> {
    return this.request<{ status: string; project_id: string; facts_seeded: number }>('/history/seed-demo', {
      method: 'POST',
    });
  }

  async askHistoricalQuestion(queryText: string, subjectEntityId?: string): Promise<HistoricalAnswerDTO> {
    return this.request<HistoricalAnswerDTO>('/history/ask', {
      method: 'POST',
      body: JSON.stringify({ query_text: queryText, subject_entity_id: subjectEntityId }),
    });
  }
}

export const api = new ApiClient();
