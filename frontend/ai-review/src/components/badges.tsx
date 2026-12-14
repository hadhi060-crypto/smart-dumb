import { Badge, type EventStatus, type SourceType } from '@smartdump/shared';

const SOURCE: Record<SourceType, { label: string; tone: 'green' | 'blue' | 'amber' }> = {
  live_camera: { label: 'LIVE CAMERA', tone: 'green' },
  recorded_video: { label: 'RECORDED VIDEO', tone: 'blue' },
  simulation: { label: 'SIMULATION', tone: 'amber' },
};
/** INV-12: live, recorded and simulated sources are always visibly distinguishable. */
export const SourceTypeBadge = ({ type }: { type: SourceType }) =>
  <Badge tone={SOURCE[type].tone} data-testid="source-type-badge">{SOURCE[type].label}</Badge>;

const STATUS: Record<EventStatus, { label: string; tone: 'neutral' | 'green' | 'red' | 'amber' }> = {
  pending_review: { label: 'Pending review', tone: 'neutral' },
  accepted: { label: 'Accepted', tone: 'green' },
  rejected: { label: 'Rejected', tone: 'red' },
  needs_more_evidence: { label: 'Needs more evidence', tone: 'amber' },
};
export const StatusBadge = ({ status }: { status: EventStatus }) => <Badge tone={STATUS[status].tone}>{STATUS[status].label}</Badge>;

/** INV-06: a model score, never presented as a probability. */
export const ModelScore = ({ score }: { score: number }) =>
  <span title="Model score - not a calibrated probability">Model score {score.toFixed(2)}</span>;

export const fmtTime = (iso: string): string => new Date(iso).toLocaleString();
export const humanType = (t: string): string => t.replaceAll('_', ' ');
