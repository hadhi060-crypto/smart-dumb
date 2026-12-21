import { useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { api, Card, Empty, ErrorState, Loading, MapView, type IncidentList, type IncidentStatus } from '@smartdump/shared';
import { INCIDENT_COLOR, IncidentStatusBadge, SourceTypeBadge, TestDataBadge, fmtTime } from '../components/badges';

const PAGE = 25;
const STATUSES: IncidentStatus[] = ['open', 'reopened', 'in_progress', 'cleanup_submitted', 'resolved', 'closed_invalid'];

export function IncidentsPage() {
  const [status, setStatus] = useState('');
  const [offset, setOffset] = useState(0);
  const nav = useNavigate();
  const q = useQuery({
    queryKey: ['incidents', status, offset],
    queryFn: () => {
      const p = new URLSearchParams({ limit: String(PAGE), offset: String(offset) });
      if (status) p.set('status', status);
      return api<IncidentList>(`/incidents?${p.toString()}`);
    },
  });
  const markers = useMemo(() => (q.data?.items ?? []).filter((i) => i.lat !== null && i.lon !== null).map((i) => ({
    id: i.id, lat: i.lat!, lon: i.lon!, label: `${i.title} (${i.status})`, color: INCIDENT_COLOR[i.status], onClick: () => nav(`/incidents/${i.id}`),
  })), [q.data, nav]);
  return (
    <div className="space-y-4">
      <Card>
        <div className="flex flex-wrap items-end gap-4 border-b border-slate-200 p-4">
          <h1 className="mr-auto text-lg font-semibold">Incidents</h1>
          <label className="text-sm">Status
            <select aria-label="Status filter" className="ml-2 rounded-md border border-slate-400 px-2 py-1" value={status}
              onChange={(e) => { setStatus(e.target.value); setOffset(0); }}>
              <option value="">All</option>
              {STATUSES.map((s) => <option key={s} value={s}>{s.replaceAll('_', ' ')}</option>)}
            </select>
          </label>
        </div>
        {q.isLoading && <Loading label="Loading incidents…" />}
        {q.isError && <ErrorState error={q.error} onRetry={() => void q.refetch()} />}
        {q.data && q.data.items.length === 0 && <Empty>No incidents match this filter.</Empty>}
        {q.data && q.data.items.length > 0 && (
          <>
            <ul className="divide-y divide-slate-200">
              {q.data.items.map((i) => (
                <li key={i.id}>
                  <Link to={`/incidents/${i.id}`} className="flex flex-wrap items-center gap-2 px-4 py-3 hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-blue-600">
                    <span className="font-medium">{i.title}</span>
                    <IncidentStatusBadge status={i.status} />
                    {i.source_types.map((s) => <SourceTypeBadge key={s} type={s} />)}
                    {i.has_test_data && <TestDataBadge />}
                    <span className="ml-auto text-sm text-slate-700">{i.event_count} event(s) · last {fmtTime(i.last_event_at)}</span>
                  </Link>
                </li>
              ))}
            </ul>
            <div className="flex items-center justify-between border-t border-slate-200 p-3 text-sm">
              <span>{q.data.total} total</span>
              <span className="space-x-2">
                <button className="underline disabled:opacity-40" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>Previous</button>
                <button className="underline disabled:opacity-40" disabled={offset + PAGE >= q.data.total} onClick={() => setOffset(offset + PAGE)}>Next</button>
              </span>
            </div>
          </>
        )}
      </Card>
      <Card><div className="p-3">
        <h2 className="mb-2 text-sm font-semibold">Map (this page of results)</h2>
        <MapView ariaLabel="Map of incidents" markers={markers} height={340} />
        {markers.length === 0 && <p className="mt-2 text-xs text-slate-600">No incident on this page has a known location, so nothing can be drawn.</p>}
      </div></Card>
    </div>
  );
}
