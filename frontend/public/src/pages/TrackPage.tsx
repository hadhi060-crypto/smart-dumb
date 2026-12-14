import { useState, type FormEvent } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { api, ApiError, Badge, Button, Card, CardBody, Loading, TextInput, type PublicTracking } from '@smartdump/shared';

const TONE: Record<string, 'neutral' | 'amber' | 'blue' | 'green' | 'red'> = {
  received: 'neutral', merged: 'neutral', linked: 'blue', reported: 'amber', in_progress: 'blue', cleanup_awaiting_check: 'amber', resolved: 'green', rejected: 'red',
};

export function TrackPage() {
  const { code: param } = useParams();
  const nav = useNavigate();
  const [input, setInput] = useState(param ?? '');
  const q = useQuery({
    queryKey: ['track', param], enabled: !!param,
    queryFn: () => api<PublicTracking>(`/public/reports/${encodeURIComponent(param!)}`),
  });
  const onSubmit = (e: FormEvent) => { e.preventDefault(); const c = input.trim(); if (c) nav(`/track/${encodeURIComponent(c)}`); };
  const notFound = q.error instanceof ApiError && q.error.status === 404;
  const limited = q.error instanceof ApiError && q.error.status === 429;
  return (
    <div className="space-y-4">
      <Card><CardBody>
        <form onSubmit={onSubmit} className="flex flex-wrap items-end gap-2">
          <div className="min-w-0 flex-1"><TextInput label="Tracking code" placeholder="SD-XXXXX-XXXXX-XXXXX-XXXXX" value={input} onChange={(e) => setInput(e.target.value)} autoComplete="off" /></div>
          <Button type="submit">Look up</Button>
        </form>
      </CardBody></Card>
      {q.isLoading && <Loading label="Looking up your report…" />}
      {notFound && <p role="alert" className="rounded-md bg-amber-50 p-3 text-sm text-amber-900">No report found for this code. Check it and try again.</p>}
      {limited && <p role="alert" className="rounded-md bg-amber-50 p-3 text-sm text-amber-900">Too many lookups. Please wait a minute.</p>}
      {q.isError && !notFound && !limited && <p role="alert" className="rounded-md bg-red-50 p-3 text-sm text-red-900">Could not reach the server. Please try again.</p>}
      {q.data && (
        <Card><CardBody className="space-y-2">
          <p className="font-mono text-sm">{q.data.tracking_code}</p>
          <p><Badge tone={TONE[q.data.status] ?? 'neutral'}>{q.data.status_label}</Badge></p>
          <p className="text-sm text-slate-700">Submitted on {q.data.submitted_on}</p>
        </CardBody></Card>
      )}
    </div>
  );
}
