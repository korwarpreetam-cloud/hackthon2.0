export type UncertaintyStatus =
  | 'CONFIDENTLY_SUPPORTED'
  | 'PARTIALLY_SUPPORTED'
  | 'CONFLICTING_EVIDENCE'
  | 'INSUFFICIENT_EVIDENCE'
  | 'AMBIGUOUS_EVIDENCE'
  | 'REQUIRES_HUMAN_REVIEW'
  | 'STALE_EVIDENCE'
  | 'UNAUTHORIZED_QUERY';

export type QueryIntent =
  | 'DECISION_QUERY'
  | 'RATIONALE_QUERY'
  | 'APPROVAL_QUERY'
  | 'PROJECT_STATUS'
  | 'OWNERSHIP_QUERY'
  | 'IMPACT_QUERY'
  | 'CONTRADICTION_QUERY'
  | 'TEMPORAL_QUERY'
  | 'POLICY_QUERY'
  | 'DEPENDENCY_QUERY'
  | 'COMPARISON_QUERY'
  | 'KNOWLEDGE_DISCOVERY'
  | 'VERIFICATION_STATUS'
  | 'GENERAL_QUERY';

export type KnowledgeRecordType =
  | 'ENTITY'
  | 'CLAIM'
  | 'DECISION'
  | 'EVENT'
  | 'RATIONALE'
  | 'RELATIONSHIP';

export type ValidationStatus =
  | 'SUPPORTED'
  | 'CONTRADICTED'
  | 'PARTIALLY_SUPPORTED'
  | 'UNVERIFIABLE'
  | 'UNVERIFIED'
  | 'TEMPORALLY_SUPERSEDED'
  | 'REQUIRES_HUMAN_REVIEW'
  | 'UNRESOLVED_AMBIGUITY';

export interface CitationDTO {
  record_id: string;
  source_document_id: string;
  source_chunk_id?: string | null;
  quoted_text: string;
  exact_match?: boolean;
  verification_status?: string;
  validation_status?: string;
}

export interface IntelligenceResponseDTO {
  query_id: string;
  original_query: string;
  interpreted_intent: QueryIntent;
  answer: string;
  structured_results: Record<string, any>;
  knowledge_record_ids: string[];
  evidence_citations: CitationDTO[];
  validation_context: {
    records_evaluated: number;
    quality_metrics: {
      precision: number;
      citation_accuracy: number;
      hallucination_score: number;
      latency_seconds?: number;
    };
  };
  temporal_context: {
    as_of_date?: string | null;
  };
  uncertainty_status: UncertaintyStatus;
  unresolved_questions: string[];
  services_invoked: string[];
  generated_at: string;
}

export interface OverviewMetricsDTO {
  total_documents: number;
  total_knowledge_records: number;
  total_decisions: number;
  total_projects: number;
  total_validated_claims: number;
  pending_human_reviews: number;
  active_conflicts: number;
  recently_updated_knowledge: number;
}

export interface RecentActivityItemDTO {
  id: string;
  timestamp: string;
  activity_type: string;
  title: string;
  description: string;
  record_id?: string | null;
  record_type?: string | null;
  project_name?: string | null;
}

export interface KnowledgeHealthDTO {
  unresolved_conflicts: number;
  unverified_claims: number;
  broken_provenance: number;
  stale_information: number;
  pending_reviews: number;
  unverified_approvals: number;
}

export interface PersonalWorkItemDTO {
  task_id: string;
  target_record_id: string;
  target_record_type: string;
  reason: string;
  priority: string;
  status: string;
  assigned_to?: string | null;
  created_at: string;
}

export interface OverviewDashboardResponse {
  metrics: OverviewMetricsDTO;
  activities: RecentActivityItemDTO[];
  health: KnowledgeHealthDTO;
  recent_decisions: any[];
  projects: any[];
  personal_work_queue: PersonalWorkItemDTO[];
  generated_at: string;
}

export interface NotificationDTO {
  id: string;
  category: string;
  title: string;
  message: string;
  target_record_id?: string | null;
  target_record_type?: string | null;
  timestamp: string;
  is_read: boolean;
  severity: 'INFO' | 'WARNING' | 'ALERT';
}

export interface ChatMessageDTO {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  timestamp: string;
  interpreted_intent?: QueryIntent | null;
  uncertainty_status?: UncertaintyStatus | null;
  evidence_citations?: CitationDTO[];
  structured_results?: Record<string, any>;
  unresolved_questions?: string[];
}

export interface ChatConversationDTO {
  conversation_id: string;
  title: string;
  created_at: string;
  updated_at: string;
  messages: ChatMessageDTO[];
}

export interface KnowledgeRecordDTO {
  id: string;
  canonical_identifier?: string | null;
  title: string;
  description?: string | null;
  record_type: string;
  lifecycle_status: string;
  validation_status: string;
  project_id?: string | null;
  source_document_id?: string | null;
  version_number: number;
  effective_from?: string | null;
  effective_to?: string | null;
  recorded_at?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface EvidenceReferenceDTO {
  id: string;
  evidence_id: string;
  source_document_id: string;
  quoted_text: string;
  source_location?: string | null;
  is_direct_evidence: boolean;
  created_at: string;
}

export interface ReviewAuditDTO {
  id: string;
  relationship_id: string;
  action: string;
  actor_user_id: string;
  actor_name: string;
  previous_status: string;
  new_status: string;
  review_notes?: string | null;
  created_at: string;
}

export interface RelationshipDTO {
  id: string;
  source_record_id: string;
  source_node_type: string;
  target_record_id: string;
  target_node_type: string;
  relationship_type: string;
  confidence: number;
  lifecycle_status: string;
  verification_status: string;
  organization_id: string;
  source_document_id?: string | null;
  source_document_version: number;
  exact_quote?: string | null;
  source_location?: string | null;
  evidence_classification: string;
  evidence_validation_status: string;
  valid_from?: string | null;
  valid_to?: string | null;
  recorded_at: string;
  superseded_at?: string | null;
  confidence_score: number;
  validation_reason?: string | null;
  reviewed_by_user_id?: string | null;
  reviewed_at?: string | null;
  dispute_reason?: string | null;
  classification: string;
  is_restricted: boolean;
  creation_source: string;
  update_reason?: string | null;
  created_at: string;
  updated_at: string;
  evidence_links: EvidenceReferenceDTO[];
  review_audits: ReviewAuditDTO[];
}

export interface GraphNodeDTO {
  id: string;
  title: string;
  record_type?: string;
  node_type?: string;
  canonical_identifier?: string;
  description?: string | null;
  classification?: string;
  lifecycle_status: string;
  validation_status: string;
  project_id?: string | null;
  aliases?: string[];
  attributes?: Record<string, any>;
  created_at?: string | null;
}

export interface GraphEdgeDTO {
  id: string;
  source_record_id: string;
  target_record_id: string;
  relationship_type: string;
  confidence: number;
  verification_status?: string;
  exact_quote?: string | null;
  valid_from?: string | null;
  valid_to?: string | null;
}

export interface KnowledgeGraphViewDTO {
  root_node_id: string;
  nodes: GraphNodeDTO[];
  edges: GraphEdgeDTO[];
  depth_reached: number;
}

export interface GraphExploreResponse {
  nodes: GraphNodeDTO[];
  relationships: RelationshipDTO[];
  total_nodes: number;
  total_relationships: number;
  start_node_id?: string | null;
  depth: number;
}

export interface PathHopDTO {
  source_node: GraphNodeDTO;
  relationship: RelationshipDTO;
  target_node: GraphNodeDTO;
  hop_index: number;
  evidence_summary: string;
}

export interface GraphPathDTO {
  start_node_id: string;
  end_node_id: string;
  path_length: number;
  hops: PathHopDTO[];
  overall_confidence: number;
  is_verified_path: boolean;
}

export interface GraphPathsResponse {
  paths: GraphPathDTO[];
  total_paths_found: number;
  search_depth: number;
}

export interface IntegrityIssueDTO {
  id: string;
  category: string;
  severity: string;
  issue_type: string;
  relationship_id?: string | null;
  source_node_id?: string | null;
  target_node_id?: string | null;
  description: string;
  suggested_remediation: string;
  detected_at: string;
}

export interface GraphIntegrityReportDTO {
  total_relationships: number;
  verified_count: number;
  inferred_count: number;
  requires_review_count: number;
  disputed_count: number;
  rejected_count: number;
  superseded_count: number;
  missing_evidence_count: number;
  orphaned_edges_count: number;
  cycles_detected_count: number;
  overall_integrity_score: number;
  issues: IntegrityIssueDTO[];
  generated_at: string;
}

export interface RelationshipReviewQueueItem {
  relationship: RelationshipDTO;
  source_node?: GraphNodeDTO | null;
  target_node?: GraphNodeDTO | null;
  flag_reason: string;
  days_in_queue: number;
}

export interface DecisionIntelligenceDTO {
  canonical_decision_id: string;
  title: string;
  description?: string;
  project_id?: string;
  stated_status: string;
  approval_status: string;
  authority_status: string;
  approver_id?: string;
  approver_name?: string;
  rationales: any[];
  timeline: any[];
  impacted_projects: string[];
}

// -------------------------------------------------------------
// Feature 02: Decision Authority & Lifecycle Interfaces
// -------------------------------------------------------------

export type DecisionLifecycleStatusType =
  | 'PROPOSED'
  | 'UNDER_REVIEW'
  | 'APPROVED'
  | 'CONDITIONALLY_APPROVED'
  | 'REJECTED'
  | 'IMPLEMENTED'
  | 'REVOKED'
  | 'SUPERSEDED'
  | 'UNKNOWN';

export type EvidenceClassificationType =
  | 'APPROVAL_EVIDENCE'
  | 'PROPOSAL_EVIDENCE'
  | 'REJECTION_EVIDENCE'
  | 'REVOCATION_EVIDENCE'
  | 'IMPLEMENTATION_EVIDENCE'
  | 'CONTRADICTING_EVIDENCE'
  | 'CONTEXTUAL_EVIDENCE';

export interface DecisionEvidenceItemDTO {
  evidence_id: string;
  source_document_id: string;
  source_document_name?: string | null;
  source_chunk_id?: string | null;
  page_number?: number | null;
  char_offsets?: { start: number; end: number } | null;
  exact_quote: string;
  evidence_classification: EvidenceClassificationType;
  validation_status: string;
  evidence_timestamp?: string | null;
  extracted_actor?: string | null;
}

export interface DecisionHistoryItemDTO {
  id: string;
  decision_id: string;
  previous_status?: string | null;
  new_status: string;
  transition_reason: string;
  actor_id?: string | null;
  actor_role?: string | null;
  authority_status?: string | null;
  evidence_id?: string | null;
  source_document_id?: string | null;
  created_at: string;
  metadata: Record<string, any>;
}

export interface DecisionListItemDTO {
  id: string;
  title: string;
  category: string;
  project_id?: string | null;
  project_name?: string | null;
  department?: string | null;
  decision_maker_id?: string | null;
  decision_maker_name?: string | null;
  approver_id?: string | null;
  approver_name?: string | null;
  authority_status: string;
  decision_status: string;
  proposed_amount?: number | null;
  approved_amount?: number | null;
  currency: string;
  effective_date?: string | null;
  last_updated: string;
  evidence_status: string;
  confidence_status: string;
  has_conflicting_evidence: boolean;
  evidence_count: number;
}

export interface DecisionDetailResponseDTO {
  id: string;
  title: string;
  description: string;
  category: string;
  project_id?: string | null;
  project_name?: string | null;
  department?: string | null;
  decision_maker_id?: string | null;
  decision_maker_name?: string | null;
  approver_id?: string | null;
  approver_name?: string | null;
  authority_status: string;
  authority_explanation: string;
  decision_status: string;
  decision_conditions: string[];
  proposed_amount?: number | null;
  approved_amount?: number | null;
  currency: string;
  effective_date?: string | null;
  revocation_date?: string | null;
  superseded_by_id?: string | null;
  superseded_by_title?: string | null;
  previous_decision_id?: string | null;
  previous_decision_title?: string | null;
  evidence_status: string;
  confidence_status: string;
  source_document_id?: string | null;
  supporting_evidence: DecisionEvidenceItemDTO[];
  contradicting_evidence: DecisionEvidenceItemDTO[];
  history: DecisionHistoryItemDTO[];
  created_at: string;
  updated_at: string;
}

export interface DecisionDashboardMetricsDTO {
  total_decisions: number;
  approved_decisions: number;
  proposed_decisions: number;
  under_review_decisions: number;
  revoked_decisions: number;
  conditionally_approved_decisions: number;
  implemented_decisions: number;
  superseded_decisions: number;
  requires_human_review_count: number;
  conflicting_evidence_count: number;
}

export interface DecisionComparisonEventItemDTO {
  event_id: string;
  event_type: 'PROPOSAL' | 'DISCUSSION' | 'APPROVAL' | 'IMPLEMENTATION' | 'AMENDMENT' | 'REVERSAL' | 'SUPERSESSION' | string;
  title: string;
  description: string;
  valid_time?: string | null;
  recorded_time?: string | null;
  actor_id?: string | null;
  actor_name?: string | null;
  actor_role?: string | null;
  authority_status?: string | null;
  rationale?: string | null;
  conditions: string[];
  source_document_id?: string | null;
  source_document_name?: string | null;
  source_type?: string | null;
  source_version?: number | null;
  exact_quote?: string | null;
  source_location?: string | null;
  evidence_validation_status: string;
  has_conflict_warning: boolean;
  conflict_details?: string | null;
  is_missing_evidence: boolean;
}

export interface DecisionComparisonEvidenceItemDTO {
  evidence_id: string;
  source_document_id?: string | null;
  source_document_name?: string | null;
  source_type?: string | null;
  source_version?: number | null;
  exact_quote?: string | null;
  source_location?: string | null;
  classification: string;
  validation_status: string;
  has_conflict: boolean;
  conflict_summary?: string | null;
  is_missing_evidence: boolean;
}

export interface DecisionComparisonNodeDTO {
  id: string;
  title: string;
  description: string;
  category: string;
  project_id?: string | null;
  project_name?: string | null;
  department?: string | null;
  lifecycle_status: string;
  stated_status: string;
  authority_status: string;
  authority_explanation: string;
  decision_maker_id?: string | null;
  decision_maker_name?: string | null;
  approver_id?: string | null;
  approver_name?: string | null;
  proposed_amount?: number | null;
  approved_amount?: number | null;
  currency: string;
  effective_date?: string | null;
  valid_time_label: string;
  recorded_time_label: string;
  created_at: string;
  updated_at: string;
  conditions: string[];
  events: DecisionComparisonEventItemDTO[];
  supporting_evidence: DecisionComparisonEvidenceItemDTO[];
  contradicting_evidence: DecisionComparisonEvidenceItemDTO[];
  has_conflicts: boolean;
  conflict_notes?: string | null;
  classification: string;
}

export interface DecisionComparisonDifferenceDTO {
  field: string;
  label: string;
  values: Record<string, any>;
  summary: string;
}

export interface DecisionComparisonResponseDTO {
  decisions: DecisionComparisonNodeDTO[];
  differences: DecisionComparisonDifferenceDTO[];
  timeline: DecisionComparisonEventItemDTO[];
  overall_summary: string;
  total_compared: number;
  restricted_count: number;
}


export interface ProjectIntelligenceDTO {
  project_id_or_code: string;
  canonical_name: string;
  status: string;
  lead_names: string[];
  active_decisions: any[];
  milestones: any[];
  flagged_risks: any[];
}

export interface OrganizationalEntityDTO {
  entity_id_or_name: string;
  canonical_name: string;
  entity_type: string;
  department?: string;
  active_roles: string[];
  historical_roles: string[];
  owned_projects: string[];
  decisions_approved: string[];
}

// -------------------------------------------------------------
// Feature 01: Intelligence Search Interfaces
// -------------------------------------------------------------

export type SearchMode = 'HYBRID' | 'KEYWORD' | 'SEMANTIC' | 'ENTITY_AWARE' | 'EVIDENCE' | 'HISTORICAL';

export interface SearchFiltersDTO {
  project_id?: string;
  employee_id?: string;
  department?: string;
  entity_type?: string;
  decision_category?: string;
  document_type?: string;
  record_types?: string[];
  decision_status?: string;
  validation_status?: string;
  date_from?: string;
  date_to?: string;
  as_of_date?: string;
  include_superseded?: boolean;
  verified_only?: boolean;
  requires_review_only?: boolean;
  has_conflicts_only?: boolean;
  insufficient_evidence_only?: boolean;
}

export interface QueryUnderstandingDTO {
  raw_query: string;
  interpreted_intent: string;
  keywords: string[];
  named_entities: string[];
  project_references: string[];
  decision_references: string[];
  date_expression?: string | null;
  is_historical: boolean;
  requires_evidence: boolean;
  clarification_suggestions: string[];
}

export interface SearchResultItemDTO {
  id: string;
  result_type: string;
  title: string;
  snippet: string;
  highlighted_terms: string[];
  relevance_score: number;
  relevance_explanation: string;
  source_document_id?: string | null;
  source_document_name?: string | null;
  source_chunk_id?: string | null;
  page_number?: number | null;
  char_offsets?: { start: number; end: number } | null;
  exact_quote?: string | null;
  classification: string;
  validation_status: string;
  uncertainty_status: string;
  has_contradiction: boolean;
  contradiction_summary?: string | null;
  conflicting_record_ids: string[];
  is_superseded: boolean;
  superseded_by_id?: string | null;
  valid_at?: string | null;
  asserted_at?: string | null;
  connected_entities: { type: string; id: string; name: string }[];
  authority_status?: string | null;
}

export interface ContradictionClusterDTO {
  cluster_id: string;
  title: string;
  description: string;
  records: SearchResultItemDTO[];
  conflict_type: string;
  severity: string;
}

export interface IntelligenceSearchRequest {
  query: string;
  search_mode?: SearchMode;
  filters?: SearchFiltersDTO;
  sort_by?: 'relevance' | 'date_desc' | 'date_asc' | 'authority';
  sort_order?: 'asc' | 'desc';
  page?: number;
  page_size?: number;
  as_of_date?: string;
}

export interface IntelligenceSearchResponse {
  search_id: string;
  query: string;
  search_mode: string;
  query_understanding: QueryUnderstandingDTO;
  applied_filters: SearchFiltersDTO;
  results: SearchResultItemDTO[];
  total_results: number;
  page: number;
  page_size: number;
  total_pages: number;
  has_more: boolean;
  execution_duration_ms: number;
  uncertainty_summary: string;
  contradictions_detected: ContradictionClusterDTO[];
  suggestions: string[];
}

export interface SearchFilterOptionsDTO {
  projects: { id: string; code: string; name: string }[];
  departments: string[];
  record_types: string[];
  decision_statuses: string[];
  validation_statuses: string[];
  search_modes: string[];
}

export interface SearchSuggestionsResponse {
  query: string;
  suggestions: string[];
  recommended_mode: string;
}

export interface SavedSearchDTO {
  id: string;
  owner_user_id: string;
  name: string;
  query_text: string;
  search_mode: string;
  filters: SearchFiltersDTO;
  sharing_scope: string;
  created_at: string;
  updated_at: string;
}

// --- Feature 03: Temporal Knowledge and Historical Reconstruction ---
export interface TemporalFactDTO {
  id: string;
  stable_fact_id: string;
  subject_entity_id: string;
  subject_type: string;
  predicate: string;
  object_value: string;
  numeric_value?: number | null;
  unit?: string | null;
  valid_from: string;
  valid_to?: string | null;
  recorded_at: string;
  superseded_at?: string | null;
  status: string;
  change_type: string;
  change_reason?: string | null;
  is_retroactive: boolean;
  source_document_id?: string | null;
  source_evidence_id?: string | null;
  source_chunk_id?: string | null;
  source_document_version?: number | null;
  source_document_date?: string | null;
  validation_status: string;
  confidence_score: number;
  classification: string;
  created_by: string;
  metadata_json: Record<string, any>;
  created_at: string;
}

export interface BitemporalQueryResponse {
  query_valid_at?: string | null;
  query_known_at?: string | null;
  total_count: number;
  facts: TemporalFactDTO[];
  as_of_summary: string;
}

export interface HistoricalComparisonItemDTO {
  subject_entity_id: string;
  subject_type: string;
  predicate: string;
  previous_value?: string | null;
  new_value?: string | null;
  diff_type: 'ADDED' | 'REMOVED' | 'CHANGED' | 'UNCHANGED';
  change_date?: string | null;
  change_reason?: string | null;
  is_retroactive: boolean;
  source_document_id?: string | null;
  evidence_quote?: string | null;
}

export interface HistoricalComparisonResponse {
  date_a: string;
  date_b: string;
  mode: string;
  known_at?: string | null;
  total_changes: number;
  changes: HistoricalComparisonItemDTO[];
  summary: string;
}

export interface EntityHistoricalStateDTO {
  subject_entity_id: string;
  subject_type: string;
  canonical_name?: string | null;
  as_of_valid_time?: string | null;
  as_of_transaction_time?: string | null;
  reconstructed_attributes: Record<string, any>;
  active_facts: TemporalFactDTO[];
  evidence_citations: Array<{
    predicate: string;
    value: string;
    source_document_id?: string;
    evidence_id?: string;
    valid_from?: string;
    recorded_at?: string;
    verification_status?: string;
  }>;
  known_conflicts: string[];
}

export interface TimelineEventDTO {
  id: string;
  event_timestamp: string;
  recorded_timestamp: string;
  subject_entity_id: string;
  subject_type: string;
  event_type: string;
  title: string;
  description: string;
  previous_value?: string | null;
  new_value?: string | null;
  change_reason?: string | null;
  is_retroactive: boolean;
  source_document_id?: string | null;
  evidence_id?: string | null;
  verification_status: string;
}

export interface TemporalValidationReportDTO {
  is_temporally_consistent: boolean;
  total_facts_inspected: number;
  overlapping_intervals_detected: number;
  retroactive_corrections_detected: number;
  out_of_order_ingestions_detected: number;
  unsupported_effective_dates_detected: number;
  anomalies: Array<Record<string, any>>;
}

export interface HistoricalAnswerDTO {
  query_text: string;
  interpreted_valid_date?: string | null;
  interpreted_known_at_date?: string | null;
  subject_entity_id?: string | null;
  predicate?: string | null;
  historical_state: Record<string, any>;
  answer_text: string;
  uncertainty_status: string;
  citations: Array<Record<string, any>>;
  corrections_or_reversals: string[];
}


