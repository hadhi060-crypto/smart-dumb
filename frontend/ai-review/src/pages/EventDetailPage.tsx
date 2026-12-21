import { Link, useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { api, ApiError, Card, CardBody, CardHeader, ErrorState, Loading, type EventDetail } from '@smartdump/shared';
import { AccessDenied } from '../components/AccessDenied';
import { EvidenceViewer } from '../components/EvidenceViewer';
import { ModelScore, SourceTypeBadge, StatusBadge, fmtTime, humanType } from '../components/badges';

function Row({ k, children }: { k: string; children: React.ReactNode }) {
  return <div className="grid grid-cols-3 gap-2 py-1 text-sm"><dt className="text-slate-600">{k}</dt><dd className="col-span-2 break-all">{children}</dd></div>;
}

export function EventDetailPage() {
  const { id = '' } = useParams();
  const q = useQuery({ queryKey: ['event', id], queryFn: () => api<EventDetail>(`/events/${id}`) });
  if (q.isLoading) return <Loading label="Loading candidate…" />;
  if (q.isError) {
    if (q.error instanceof ApiError && q.error.status === 403) return <AccessDenied />;
    if (q.error instanceof ApiError && q.error.status === 404) return <ErrorState error={q.error} />;
    return <ErrorState error={q.error} onRetry={() => void q.refetch()} />;
  }
  const e = q.data!;
  return (
    <div className="space-y-4">
      <Link to="/" className="text-sm underline">← Back to queue</Link>
      <Card>
        <CardHeader className="flex flex-wrap items-center gap-3">
          <h1 className="text-lg font-semibold capitalize">{humanType(e.event_type)}</h1>
          <SourceTypeBadge type={e.source_type} />
          <StatusBadge status={e.status} />
          {e.is_manual && <span className="rounded bg-slate-200 px-2 text-xs">manually entered</span>}
          <span className="ml-auto text-sm"><ModelScore score={e.score} /></span>
        </CardHeader>
        <CardBody>
          <p className="mb-3 rounded-md bg-slate-100 p-2 text-xs text-slate-700">
            This is an AI <strong>candidate</strong>, not a confirmed incident. A human review decision is required.
          </p>
          <dl>
            <Row k="Started (frame capture)">{fmtTime(e.started_at)}</Row>
            {e.ended_at && <Row k="Ended">{fmtTime(e.ended_at)}</Row>}
            <Row k="Received by backend">{fmtTime(e.received_at)}</Row>
            <Row k="Evidence package">{e.evidence_complete ? 'Complete' : <span className="text-amber-800">Incomplete — do not assume a full evidence package</span>}</Row>
          </dl>
        </CardBody>
      </Card>

      <Card>
        <CardHeader><h2 className="font-semibold">Provenance</h2></CardHeader>
        <CardBody>
          <dl>
            <Row k="Source">{e.source.name} <SourceTypeBadge type={e.source.source_type} /></Row>
            <Row k="Processing run">{e.run.id} ({e.run.status})</Row>
            <Row k="Model">{e.model.name} {e.model.version}</Row>
            <Row k="Weights SHA-256">{e.model.weights_sha256}</Row>
            <Row k="Contract version">{e.schema_version}</Row>
          </dl>
        </CardBody>
      </Card>

      <Card>
        <CardHeader><h2 className="font-semibold">Why the AI flagged this</h2></CardHeader>
        <CardBody>
          {e.reasoning.length === 0 ? <p className="text-sm text-slate-600">No reasoning steps were recorded.</p> : (
            <ol className="list-decimal space-y-1 pl-5 text-sm">
              {e.reasoning.map((r, i) => <li key={i}><code className="rounded bg-slate-100 px-1">{r.rule}</code> — {r.detail}</li>)}
            </ol>
          )}
        </CardBody>
      </Card>

      <Card>
        <CardHeader><h2 className="font-semibold">Evidence</h2></CardHeader>
        <CardBody>
          {e.evidence.length === 0 ? <p className="text-sm text-slate-600">No evidence files are attached to this candidate.</p> : (
            <div className="grid gap-4 md:grid-cols-2">
              {[...e.evidence].sort((x, y) => Number(y.kind === 'clip') - Number(x.kind === 'clip')).map((a) => <EvidenceViewer key={a.id} item={a} />)}
            </div>
          )}
          {!e.evidence_complete && <p className="mt-3 text-sm text-amber-800">The evidence package is incomplete. Do not assume the files shown are everything that was captured.</p>}
        </CardBody>
      </Card>
    </div>
  );
}
