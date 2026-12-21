import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, ApiError, Badge, Button, Card, CardBody, Empty, ErrorState, Loading, Select, TextInput, useAuth, type IncidentList, type StaffReport } from '@smartdump/shared';
import { fmtTime } from '../components/badges';

const errMsg = (e: unknown): string => (e instanceof ApiError ? e.message : 'Something went wrong');

function ReportCard({ r, incidents }: { r: StaffReport; incidents: { id: string; title: string }[] }) {
  const { can } = useAuth();
  const qc = useQueryClient();
  const [reason, setReason] = useState('');
  const [incidentId, setIncidentId] = useState('');
  const done = () => { setReason(''); void qc.invalidateQueries({ queryKey: ['reports'] }); void qc.invalidateQueries({ queryKey: ['incidents'] }); };
  const link = useMutation({ mutationFn: () => api(`/reports/${r.id}/link`, { method: 'POST', body: { incident_id: incidentId } }), onSuccess: done });
  const open = useMutation({ mutationFn: () => api(`/reports/${r.id}/create-incident`, { method: 'POST', body: { reason } }), onSuccess: done });
  const reject = useMutation({ mutationFn: () => api(`/reports/${r.id}/reject`, { method: 'POST', body: { reason } }), onSuccess: done });
  const err = link.error ?? open.error ?? reject.error;
  const actionable = r.status === 'received' || r.status === 'linked' || r.status === 'merged';
  return (
    <li className="space-y-2 p-4 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <code className="font-semibold">{r.tracking_code}</code><Badge tone={r.status === 'rejected' ? 'red' : r.status === 'received' ? 'amber' : 'blue'}>{r.status}</Badge>
        <span className="ml-auto text-slate-700">{fmtTime(r.created_at)} · {r.lat.toFixed(4)}, {r.lon.toFixed(4)}</span>
      </div>
      {r.description && <p>{r.description}</p>}
      <p className="text-xs text-slate-700">Reporter contact (restricted, staff only): {r.reporter_contact ?? 'none given'}</p>
      <div className="flex flex-wrap gap-2">{r.photo_asset_ids.map((a, n) => <a key={a} href={`/api/v1/evidence/${a}`} target="_blank" rel="noreferrer"><img src={`/api/v1/evidence/${a}`} alt={`Report photo ${n + 1}`} className="h-24 rounded border border-slate-300" /></a>)}</div>
      {r.incident_ids.length > 0 && <p>Linked incident: {r.incident_ids.map((i) => <Link key={i} className="mr-2 underline" to={`/incidents/${i}`}>{i.slice(0, 8)}</Link>)}</p>}
      {actionable && r.status !== 'rejected' && (
        <div className="flex flex-wrap items-end gap-2 border-t border-slate-200 pt-2">
          {can('reports.manage') && (
            <>
              <Select label="Link to incident" value={incidentId} onChange={(e) => setIncidentId(e.target.value)}>
                <option value="">Choose…</option>
                {incidents.map((i) => <option key={i.id} value={i.id}>{i.title} ({i.id.slice(0, 8)})</option>)}
              </Select>
              <Button size="sm" variant="outline" disabled={!incidentId || link.isPending} onClick={() => link.mutate()}>Link</Button>
            </>
          )}
          <TextInput label="Reason" value={reason} onChange={(e) => setReason(e.target.value)} />
          {can('incidents.manage') && r.status === 'received' && <Button size="sm" disabled={reason.trim().length < 3 || open.isPending} onClick={() => open.mutate()}>Open incident</Button>}
          {can('reports.manage') && <Button size="sm" variant="outline" disabled={reason.trim().length < 3 || reject.isPending} onClick={() => reject.mutate()}>Reject</Button>}
        </div>
      )}
      {err && <p role="alert" className="text-red-700">{errMsg(err)}</p>}
    </li>
  );
}

export function ReportsPage() {
  const q = useQuery({ queryKey: ['reports'], queryFn: () => api<{ items: StaffReport[] }>('/reports') });
  const inc = useQuery({ queryKey: ['incidents', 'linkable'], queryFn: () => api<IncidentList>('/incidents?limit=200') });
  const linkable = (inc.data?.items ?? []).filter((i) => i.status !== 'resolved' && i.status !== 'closed_invalid').map((i) => ({ id: i.id, title: i.title }));
  return (
    <Card>
      <CardBody><h1 className="text-lg font-semibold">Citizen reports</h1>
        <p className="text-sm text-slate-700">A report is not an incident. Staff decide whether to link it to a known incident, open a new one, or reject it.</p></CardBody>
      {q.isLoading && <Loading label="Loading reports…" />}
      {q.isError && <ErrorState error={q.error} onRetry={() => void q.refetch()} />}
      {q.data && q.data.items.length === 0 && <Empty>No citizen reports yet.</Empty>}
      {q.data && q.data.items.length > 0 && <ul className="divide-y divide-slate-200 border-t border-slate-200">{q.data.items.map((r) => <ReportCard key={r.id} r={r} incidents={linkable} />)}</ul>}
    </Card>
  );
}
