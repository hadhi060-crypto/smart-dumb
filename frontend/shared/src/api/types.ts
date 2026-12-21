export type SourceType = 'live_camera' | 'recorded_video' | 'simulation';
export type EventStatus = 'pending_review' | 'accepted' | 'rejected' | 'needs_more_evidence';

export interface Me {
  user: { id: string; email: string; display_name: string; is_active: boolean; roles: string[] };
  permissions: string[];
  csrf_token: string;
}

export interface EventSummary {
  id: string; event_type: string; status: EventStatus; source_type: SourceType; source_name: string;
  /** Model score. NOT a calibrated probability (INV-06). */
  score: number; started_at: string; evidence_complete: boolean; is_manual: boolean;
}
export interface EventList { items: EventSummary[]; total: number; limit: number; offset: number }

export interface EvidenceMeta { id: string; kind: string; sha256: string; size_bytes: number; captured_at: string | null }
export interface EventDetail extends EventSummary {
  ended_at: string | null; zone_id: string | null; reasoning: { rule: string; detail: string }[];
  track_refs: string[] | null; received_at: string; schema_version: string;
  run: { id: string; started_at: string; status: string; source_type: SourceType };
  model: { id: string; name: string; version: string; weights_sha256: string };
  source: { id: string; name: string; source_type: SourceType };
  evidence: EvidenceMeta[];
}

// ---------------------------------------------------------------- incidents / cases / reports (staff)
export type IncidentStatus = 'open' | 'in_progress' | 'cleanup_submitted' | 'resolved' | 'reopened' | 'closed_invalid';
export type CaseStatus = 'created' | 'assigned' | 'cleanup_submitted' | 'verified' | 'rejected_cleanup' | 'reassigned';

export interface Incident {
  id: string; title: string; status: IncidentStatus; priority: number; zone_id: string | null; location_id: string | null;
  lat: number | null; lon: number | null; first_event_at: string | null; last_event_at: string | null;
  source_types: SourceType[]; has_test_data: boolean; event_count: number; created_at: string;
}
export interface IncidentList { items: Incident[]; total: number; limit: number; offset: number }
export interface IncidentDetail extends Incident {
  events: { id: string; event_type: string; status: string; source_type: SourceType; score: number; started_at: string; is_test_data: boolean; is_manual: boolean }[];
  history: { from: string | null; to: string; actor_id: string | null; reason: string | null; at: string }[];
  cases: { id: string; status: CaseStatus }[];
  reports: { id: string; status: string }[];
}
export interface CaseSummary {
  id: string; incident_id: string; status: CaseStatus; assigned_to: string | null; assigned_to_name: string | null;
  due_at: string | null; created_at: string;
}
export interface CaseList { items: CaseSummary[]; total: number }
export interface CaseDetail extends CaseSummary {
  submissions: { id: string; submitted_by: { id: string; name: string | null }; notes: string | null; submitted_at: string; photo_asset_ids: string[] }[];
  verifications: { id: string; submission_id: string; outcome: 'verified' | 'rejected'; verified_by: { id: string; name: string | null }; notes: string | null; verified_at: string }[];
}
export interface Assignee { id: string; display_name: string }
export interface StaffReport {
  id: string; tracking_code: string; status: string; description: string | null; reporter_contact: string | null;
  lat: number; lon: number; created_at: string; merged_into_id: string | null; incident_ids: string[]; photo_asset_ids: string[];
}

// ---------------------------------------------------------------- public (restricted projection)
export interface PublicTracking { tracking_code: string; status: string; status_label: string; submitted_on: string }
export interface PublicHotspots {
  cell_size_degrees: number;
  cells: { lat: number; lon: number; total: number; by_status: Record<string, number>; includes_test_data: boolean }[];
}
export interface PublicStats { by_status: Record<string, number>; note: string }
