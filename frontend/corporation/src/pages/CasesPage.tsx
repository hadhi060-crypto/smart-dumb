import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { api, Card, Empty, ErrorState, Loading, type CaseList } from '@smartdump/shared';
import { CaseStatusBadge, fmtTime } from '../components/badges';

export function CasesPage() {
  const [mine, setMine] = useState(false);
  const [status, setStatus] = useState('');
  const q = useQuery({
    queryKey: ['cases', mine, status],
    queryFn: () => {
      const p = new URLSearchParams({ limit: '100' });
      if (mine) p.set('mine', 'true');
      if (status) p.set('status', status);
      return api<CaseList>(`/cases?${p.toString()}`);
    },
  });
  return (
    <Card>
      <div className="flex flex-wrap items-end gap-4 border-b border-slate-200 p-4">
        <h1 className="mr-auto text-lg font-semibold">Municipal cases</h1>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={mine} onChange={(e) => setMine(e.target.checked)} /> Only cases assigned to me</label>
        <label className="text-sm">Status
          <select aria-label="Case status filter" className="ml-2 rounded-md border border-slate-400 px-2 py-1" value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">All</option>
            {['created', 'assigned', 'reassigned', 'cleanup_submitted', 'rejected_cleanup', 'verified'].map((s) => <option key={s} value={s}>{s.replaceAll('_', ' ')}</option>)}
          </select>
        </label>
      </div>
      {q.isLoading && <Loading label="Loading cases…" />}
      {q.isError && <ErrorState error={q.error} onRetry={() => void q.refetch()} />}
      {q.data && q.data.items.length === 0 && <Empty>No cases match. Open a case from an incident page.</Empty>}
      {q.data && q.data.items.length > 0 && (
        <ul className="divide-y divide-slate-200">
          {q.data.items.map((c) => (
            <li key={c.id}>
              <Link to={`/cases/${c.id}`} className="flex flex-wrap items-center gap-3 px-4 py-3 hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-blue-600">
                <span className="font-medium">Case {c.id.slice(0, 8)}</span>
                <CaseStatusBadge status={c.status} />
                <span className="ml-auto text-sm text-slate-700">{c.assigned_to_name ? `Assigned to ${c.assigned_to_name}` : 'Unassigned'} · {fmtTime(c.created_at)}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
