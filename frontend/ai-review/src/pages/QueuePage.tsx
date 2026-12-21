import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { api, Card, Empty, ErrorState, Loading, type EventList, type SourceType } from '@smartdump/shared';
import { ModelScore, SourceTypeBadge, StatusBadge, fmtTime, humanType } from '../components/badges';

const PAGE = 20;

export function QueuePage() {
  const [status, setStatus] = useState('pending_review');
  const [sourceType, setSourceType] = useState('');
  const [offset, setOffset] = useState(0);
  const q = useQuery({
    queryKey: ['events', status, sourceType, offset],
    queryFn: () => {
      const p = new URLSearchParams({ limit: String(PAGE), offset: String(offset) });
      if (status) p.set('status', status);
      if (sourceType) p.set('source_type', sourceType);
      return api<EventList>(`/events?${p.toString()}`);
    },
  });
  return (
    <Card>
      <div className="flex flex-wrap items-end gap-4 border-b border-slate-200 p-4">
        <h1 className="mr-auto text-lg font-semibold">Review queue</h1>
        <label className="text-sm">Status
          <select aria-label="Status filter" className="ml-2 rounded-md border border-slate-300 px-2 py-1" value={status}
            onChange={(e) => { setStatus(e.target.value); setOffset(0); }}>
            <option value="pending_review">Pending review</option>
            <option value="needs_more_evidence">Needs more evidence</option>
            <option value="accepted">Accepted</option>
            <option value="rejected">Rejected</option>
            <option value="">All</option>
          </select>
        </label>
        <label className="text-sm">Source
          <select aria-label="Source type filter" className="ml-2 rounded-md border border-slate-300 px-2 py-1" value={sourceType}
            onChange={(e) => { setSourceType(e.target.value); setOffset(0); }}>
            <option value="">All sources</option>
            {(['live_camera', 'recorded_video', 'simulation'] as SourceType[]).map((s) => <option key={s} value={s}>{s.replace('_', ' ')}</option>)}
          </select>
        </label>
      </div>
      {q.isLoading && <Loading label="Loading review queue…" />}
      {q.isError && <ErrorState error={q.error} onRetry={() => void q.refetch()} />}
      {q.data && q.data.items.length === 0 && <Empty>No AI event candidates match these filters.</Empty>}
      {q.data && q.data.items.length > 0 && (
        <>
          <ul className="divide-y divide-slate-200">
            {q.data.items.map((e) => (
              <li key={e.id}>
                <Link to={`/events/${e.id}`} className="flex flex-wrap items-center gap-3 px-4 py-3 hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-blue-600">
                  <span className="font-medium capitalize">{humanType(e.event_type)}</span>
                  <SourceTypeBadge type={e.source_type} />
                  <StatusBadge status={e.status} />
                  {!e.evidence_complete && <span className="text-xs text-amber-800">evidence incomplete</span>}
                  <span className="ml-auto text-sm text-slate-600"><ModelScore score={e.score} /> · {e.source_name} · {fmtTime(e.started_at)}</span>
                </Link>
              </li>
            ))}
          </ul>
          <div className="flex items-center justify-between p-3 text-sm text-slate-600">
            <span>{offset + 1}–{Math.min(offset + PAGE, q.data.total)} of {q.data.total}</span>
            <span className="space-x-2">
              <button className="underline disabled:opacity-40" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>Previous</button>
              <button className="underline disabled:opacity-40" disabled={offset + PAGE >= q.data.total} onClick={() => setOffset(offset + PAGE)}>Next</button>
            </span>
          </div>
        </>
      )}
    </Card>
  );
}
