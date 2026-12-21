import { useState, type FormEvent } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  api, ApiError, Button, Card, CardBody, CardHeader, ErrorState, Loading, MapView, TextInput, useAuth,
  type CaseDetail, type IncidentDetail,
} from '@smartdump/shared';
import { CaseStatusBadge, IncidentStatusBadge, SourceTypeBadge, TestDataBadge, fmtTime, humanType } from '../components/badges';

const errMsg = (e: unknown): string => (e instanceof ApiError ? e.message : 'Something went wrong');

export function IncidentDetailPage() {
  const { id = '' } = useParams();
  const { can } = useAuth();
  const qc = useQueryClient();
  const nav = useNavigate();
  const [reason, setReason] = useState('');
  const q = useQuery({ queryKey: ['incident', id], queryFn: () => api<IncidentDetail>(`/incidents/${id}`) });
  const refresh = () => { void qc.invalidateQueries({ queryKey: ['incident', id] }); void qc.invalidateQueries({ queryKey: ['incidents'] }); };
  const createCase = useMutation({
    mutationFn: () => api<CaseDetail>(`/incidents/${id}/cases`, { method: 'POST' }),
    onSuccess: (c) => { void qc.invalidateQueries({ queryKey: ['cases'] }); nav(`/cases/${c.id}`); },
  });
  const close = useMutation({
    mutationFn: () => api(`/incidents/${id}/status`, { method: 'POST', body: { status: 'closed_invalid', reason } }),
    onSuccess: () => { setReason(''); refresh(); },
  });
  if (q.isLoading) return <Loading label="Loading incident…" />;
  if (q.isError) return <ErrorState error={q.error} onRetry={() => void q.refetch()} />;
  const i = q.data!;
  const hasActiveCase = i.cases.some((c) => c.status !== 'verified');
  const canOpenCase = can('cases.manage') && (i.status === 'open' || i.status === 'reopened') && !hasActiveCase;
  const canClose = can('incidents.manage') && ['open', 'reopened', 'in_progress'].includes(i.status);
  return (
    <div className="space-y-4">
      <Link to="/incidents" className="text-sm underline">← All incidents</Link>
      <Card>
        <CardHeader className="flex flex-wrap items-center gap-2">
          <h1 className="text-lg font-semibold">{i.title}</h1>
          <IncidentStatusBadge status={i.status} />
          {i.source_types.map((s) => <SourceTypeBadge key={s} type={s} />)}
          {i.has_test_data && <TestDataBadge />}
        </CardHeader>
        <CardBody className="space-y-3">
          <dl className="grid grid-cols-3 gap-2 text-sm">
            <dt className="text-slate-700">Priority</dt><dd className="col-span-2">{i.priority}</dd>
            <dt className="text-slate-700">First event</dt><dd className="col-span-2">{fmtTime(i.first_event_at)}</dd>
            <dt className="text-slate-700">Last event</dt><dd className="col-span-2">{fmtTime(i.last_event_at)}</dd>
          </dl>
          {i.lat !== null && i.lon !== null
            ? <MapView ariaLabel="Incident location" height={240} markers={[{ id: i.id, lat: i.lat, lon: i.lon, label: i.title }]} />
            : <p className="text-sm text-slate-600">This incident has no known location.</p>}
          {i.status === 'cleanup_submitted' && <p className="rounded-md bg-amber-50 p-2 text-sm text-amber-900">A cleanup was submitted but is <strong>not yet verified</strong>. The incident stays unresolved until a different officer verifies it.</p>}
          <div className="flex flex-wrap items-end gap-3">
            {canOpenCase && <Button onClick={() => createCase.mutate()} disabled={createCase.isPending}>Create municipal case</Button>}
            {createCase.isError && <p role="alert" className="text-sm text-red-700">{errMsg(createCase.error)}</p>}
          </div>
          {canClose && (
            <form className="flex flex-wrap items-end gap-2 border-t border-slate-200 pt-3" onSubmit={(e: FormEvent) => { e.preventDefault(); close.mutate(); }}>
              <TextInput label="Reason to close as invalid" value={reason} onChange={(e) => setReason(e.target.value)} required minLength={3} />
              <Button type="submit" variant="outline" disabled={close.isPending}>Close as invalid</Button>
              {close.isError && <p role="alert" className="text-sm text-red-700">{errMsg(close.error)}</p>}
            </form>
          )}
        </CardBody>
      </Card>

      <Card>
        <CardHeader><h2 className="font-semibold">Cases</h2></CardHeader>
        <CardBody>
          {i.cases.length === 0 ? <p className="text-sm text-slate-600">No municipal case yet. Creating one is a deliberate officer action.</p> : (
            <ul className="space-y-1 text-sm">{i.cases.map((c) => <li key={c.id}><Link className="underline" to={`/cases/${c.id}`}>Case {c.id.slice(0, 8)}</Link> <CaseStatusBadge status={c.status} /></li>)}</ul>
          )}
        </CardBody>
      </Card>

      <Card>
        <CardHeader><h2 className="font-semibold">Linked AI events ({i.events.length})</h2></CardHeader>
        <CardBody>
          <ul className="space-y-1 text-sm">
            {i.events.map((e) => (
              <li key={e.id} className="flex flex-wrap items-center gap-2">
                <span className="capitalize">{humanType(e.event_type)}</span><SourceTypeBadge type={e.source_type} />
                {e.is_test_data && <TestDataBadge />}
                {e.is_manual && <span className="rounded bg-slate-200 px-2 text-xs">manually entered</span>}
                <span title="Model score - not a calibrated probability">Model score {e.score.toFixed(2)}</span>
                <span className="text-slate-600">{fmtTime(e.started_at)}</span>
              </li>
            ))}
            {i.events.length === 0 && <li className="text-slate-600">No AI events (this incident came from a citizen report).</li>}
          </ul>
        </CardBody>
      </Card>

      <Card>
        <CardHeader><h2 className="font-semibold">History</h2></CardHeader>
        <CardBody>
          <ol className="space-y-2 text-sm">
            {i.history.map((h, k) => (
              <li key={k}><span className="text-slate-600">{fmtTime(h.at)}</span> · {h.from ? `${h.from} → ` : ''}<strong>{h.to}</strong>{h.reason ? <span className="text-slate-700"> - {h.reason}</span> : null}</li>
            ))}
          </ol>
        </CardBody>
      </Card>
      {i.reports.length > 0 && <p className="text-sm text-slate-700">{i.reports.length} citizen report(s) linked to this incident.</p>}
    </div>
  );
}
