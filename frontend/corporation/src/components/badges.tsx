import { Badge, type CaseStatus, type IncidentStatus, type SourceType } from '@smartdump/shared';

const SRC: Record<SourceType, { label: string; tone: 'green' | 'blue' | 'amber' }> = {
  live_camera: { label: 'LIVE CAMERA', tone: 'green' },
  recorded_video: { label: 'RECORDED VIDEO', tone: 'blue' },
  simulation: { label: 'SIMULATION', tone: 'amber' },
};
/** INV-12: live / recorded / simulated stay distinguishable wherever an incident appears. */
export const SourceTypeBadge = ({ type }: { type: SourceType }) => <Badge tone={SRC[type].tone} data-testid="source-type-badge">{SRC[type].label}</Badge>;
export const TestDataBadge = () => <Badge tone="amber" data-testid="test-data-badge" title="Created from simulated or mock data - not real AI output">Test data</Badge>;

const INC: Record<IncidentStatus, { label: string; tone: 'neutral' | 'green' | 'red' | 'amber' | 'blue' }> = {
  open: { label: 'Open', tone: 'red' }, reopened: { label: 'Reopened', tone: 'red' }, in_progress: { label: 'In progress', tone: 'blue' },
  cleanup_submitted: { label: 'Cleanup submitted - awaiting verification', tone: 'amber' }, resolved: { label: 'Resolved (verified)', tone: 'green' },
  closed_invalid: { label: 'Closed - invalid', tone: 'neutral' },
};
export const IncidentStatusBadge = ({ status }: { status: IncidentStatus }) => <Badge tone={INC[status].tone}>{INC[status].label}</Badge>;
export const incidentLabel = (s: IncidentStatus): string => INC[s].label;
export const INCIDENT_COLOR: Record<IncidentStatus, string> = {
  open: '#dc2626', reopened: '#dc2626', in_progress: '#2563eb', cleanup_submitted: '#d97706', resolved: '#16a34a', closed_invalid: '#64748b',
};

const CASE: Record<CaseStatus, { label: string; tone: 'neutral' | 'green' | 'red' | 'amber' | 'blue' }> = {
  created: { label: 'Created - needs assignment', tone: 'neutral' }, assigned: { label: 'Assigned', tone: 'blue' },
  reassigned: { label: 'Reassigned', tone: 'blue' }, cleanup_submitted: { label: 'Cleanup submitted', tone: 'amber' },
  verified: { label: 'Verified', tone: 'green' }, rejected_cleanup: { label: 'Cleanup rejected', tone: 'red' },
};
export const CaseStatusBadge = ({ status }: { status: CaseStatus }) => <Badge tone={CASE[status].tone}>{CASE[status].label}</Badge>;

export const fmtTime = (iso: string | null): string => (iso ? new Date(iso).toLocaleString() : '-');
export const humanType = (t: string): string => t.replaceAll('_', ' ');
