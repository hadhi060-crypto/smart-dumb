import { useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api, Card, CardBody, CardHeader, Empty, ErrorState, Loading, MapView, type PublicHotspots, type PublicStats } from '@smartdump/shared';

const LABEL: Record<string, string> = {
  reported: 'Reported', in_progress: 'Cleanup in progress', cleanup_awaiting_check: 'Cleanup done, awaiting check', resolved: 'Resolved',
};
const COLOR: Record<string, string> = { reported: '#dc2626', in_progress: '#2563eb', cleanup_awaiting_check: '#d97706', resolved: '#16a34a' };
const PRIORITY = ['reported', 'in_progress', 'cleanup_awaiting_check', 'resolved'];

export function MapPage() {
  const hs = useQuery({ queryKey: ['hotspots'], queryFn: () => api<PublicHotspots>('/public/hotspots') });
  const st = useQuery({ queryKey: ['stats'], queryFn: () => api<PublicStats>('/public/stats') });
  const markers = useMemo(() => (hs.data?.cells ?? []).map((c) => {
    const worst = PRIORITY.find((p) => (c.by_status[p] ?? 0) > 0) ?? 'resolved';
    return { id: `${c.lat},${c.lon}`, lat: c.lat, lon: c.lon, color: COLOR[worst] ?? '#64748b', radius: 10 + Math.min(c.total, 10) * 2,
      label: `${c.total} issue(s) in this area${c.includes_test_data ? ' (includes demo data)' : ''}` };
  }), [hs.data]);
  return (
    <div className="space-y-4">
      <Card>
        <CardHeader><h2 className="font-semibold">Waste hotspots</h2></CardHeader>
        <CardBody className="space-y-3">
          <p className="text-sm text-slate-700">Areas are shown approximately (about 500 m) to protect privacy. No individual locations, people or cameras are shown.</p>
          {hs.isLoading && <Loading label="Loading map…" />}
          {hs.isError && <ErrorState error={hs.error} onRetry={() => void hs.refetch()} />}
          {hs.data && <MapView ariaLabel="Map of waste hotspots" markers={markers} height={340} />}
          {hs.data && hs.data.cells.length === 0 && <Empty>No known issues right now.</Empty>}
          <ul className="flex flex-wrap gap-3 text-xs" aria-label="Legend">
            {PRIORITY.map((p) => <li key={p} className="flex items-center gap-1"><span aria-hidden className="inline-block h-3 w-3 rounded-full" style={{ background: COLOR[p] }} />{LABEL[p]}</li>)}
          </ul>
          {hs.data?.cells.some((c) => c.includes_test_data) && <p className="rounded-md bg-amber-50 p-2 text-xs text-amber-900">Some areas include demonstration (test) data.</p>}
        </CardBody>
      </Card>
      {hs.data && hs.data.cells.length > 0 && (
        <Card>
          <CardHeader><h2 className="font-semibold">Areas as a list</h2></CardHeader>
          <CardBody>
            <ul className="space-y-1 text-sm">
              {hs.data.cells.map((c) => (
                <li key={`${c.lat},${c.lon}`}>{c.total} issue(s) near {c.lat.toFixed(3)}, {c.lon.toFixed(3)} - {Object.entries(c.by_status).map(([k, v]) => `${v} ${LABEL[k] ?? k}`).join(', ')}{c.includes_test_data ? ' (demo data)' : ''}</li>
              ))}
            </ul>
          </CardBody>
        </Card>
      )}
      {st.data && (
        <Card><CardHeader><h2 className="font-semibold">Progress</h2></CardHeader><CardBody>
          <dl className="grid grid-cols-2 gap-2 text-sm">
            {PRIORITY.map((p) => <div key={p}><dt className="text-slate-700">{LABEL[p]}</dt><dd className="text-2xl font-semibold">{st.data!.by_status[p] ?? 0}</dd></div>)}
          </dl>
        </CardBody></Card>
      )}
    </div>
  );
}
