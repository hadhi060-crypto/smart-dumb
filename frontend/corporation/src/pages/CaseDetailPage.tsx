import { useState, type FormEvent } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  api, ApiError, Button, Card, CardBody, CardHeader, ErrorState, Loading, Select, TextArea, TextInput, useAuth,
  type Assignee, type CaseDetail,
} from '@smartdump/shared';
import { CaseStatusBadge, fmtTime } from '../components/badges';

const errMsg = (e: unknown): string => (e instanceof ApiError ? e.message : 'Something went wrong');
const MAX_BYTES = 10 * 1024 * 1024;

function ErrorLine({ e }: { e: unknown }) { return e ? <p role="alert" className="text-sm text-red-700">{errMsg(e)}</p> : null; }

export function CaseDetailPage() {
  const { id = '' } = useParams();
  const { me, can } = useAuth();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ['case', id], queryFn: () => api<CaseDetail>(`/cases/${id}`) });
  const done = () => { void qc.invalidateQueries({ queryKey: ['case', id] }); void qc.invalidateQueries({ queryKey: ['cases'] }); void qc.invalidateQueries({ queryKey: ['incident'] }); void qc.invalidateQueries({ queryKey: ['incidents'] }); };

  const c = q.data;
  const needsAssignee = !!c && (c.status === 'created' || c.status === 'rejected_cleanup') && can('cases.assign');
  const assignees = useQuery({ queryKey: ['assignees'], queryFn: () => api<Assignee[]>('/cases/assignees'), enabled: needsAssignee });
  const [assignee, setAssignee] = useState('');
  const [due, setDue] = useState('');
  const assign = useMutation({
    mutationFn: () => api(`/cases/${id}/assign`, { method: 'POST', body: { assignee_id: assignee, due_at: due ? new Date(due).toISOString() : null } }),
    onSuccess: done,
  });

  const [files, setFiles] = useState<File[]>([]);
  const [notes, setNotes] = useState('');
  const [fileError, setFileError] = useState<string | null>(null);
  const submit = useMutation({
    mutationFn: () => {
      const form = new FormData();
      files.forEach((f) => form.append('photos', f));
      if (notes) form.append('notes', notes);
      return api(`/cases/${id}/cleanup`, { method: 'POST', form });
    },
    onSuccess: () => { setFiles([]); setNotes(''); done(); },
  });
  function pick(list: FileList | null) {
    const arr = Array.from(list ?? []);
    setFileError(null);
    if (arr.length > 5) return setFileError('At most 5 photos.');
    const bad = arr.find((f) => !['image/jpeg', 'image/png'].includes(f.type) || f.size > MAX_BYTES);
    if (bad) return setFileError(`${bad.name}: only JPEG or PNG up to 10 MB are accepted.`);
    setFiles(arr);
  }

  const [outcome, setOutcome] = useState<'verified' | 'rejected'>('verified');
  const [vNotes, setVNotes] = useState('');
  const verify = useMutation({
    mutationFn: () => api(`/cases/${id}/verify`, { method: 'POST', body: { outcome, notes: vNotes || null } }),
    onSuccess: () => { setVNotes(''); done(); },
  });

  if (q.isLoading) return <Loading label="Loading case…" />;
  if (q.isError) return <ErrorState error={q.error} onRetry={() => void q.refetch()} />;
  const k = c!;
  const mine = k.assigned_to === me?.user.id;
  const canSubmit = can('cases.submit_cleanup') && mine && (k.status === 'assigned' || k.status === 'reassigned');
  const latest = k.submissions[k.submissions.length - 1];
  const canVerify = can('cases.verify') && k.status === 'cleanup_submitted';
  const isSubmitter = !!latest && latest.submitted_by.id === me?.user.id;

  return (
    <div className="space-y-4">
      <Link to={`/incidents/${k.incident_id}`} className="text-sm underline">← Incident</Link>
      <Card>
        <CardHeader className="flex flex-wrap items-center gap-3">
          <h1 className="text-lg font-semibold">Case {k.id.slice(0, 8)}</h1>
          <CaseStatusBadge status={k.status} />
          <span className="ml-auto text-sm text-slate-700">{k.assigned_to_name ? `Assigned to ${k.assigned_to_name}` : 'Unassigned'}{k.due_at ? ` · due ${fmtTime(k.due_at)}` : ''}</span>
        </CardHeader>
        <CardBody className="space-y-4">
          {k.status === 'rejected_cleanup' && <p className="rounded-md bg-red-50 p-2 text-sm text-red-900">The last cleanup was rejected on verification. Assign someone to redo it.</p>}
          {needsAssignee && (
            <form className="flex flex-wrap items-end gap-3" onSubmit={(e: FormEvent) => { e.preventDefault(); assign.mutate(); }}>
              <Select label="Assign to" required value={assignee} onChange={(e) => setAssignee(e.target.value)}>
                <option value="">Choose an officer…</option>
                {(assignees.data ?? []).map((a) => <option key={a.id} value={a.id}>{a.display_name}</option>)}
              </Select>
              <TextInput label="Due (optional)" type="datetime-local" value={due} onChange={(e) => setDue(e.target.value)} />
              <Button type="submit" disabled={!assignee || assign.isPending}>{k.status === 'rejected_cleanup' ? 'Reassign' : 'Assign'}</Button>
              <ErrorLine e={assign.error} />
            </form>
          )}
          {canSubmit && (
            <form className="space-y-3 border-t border-slate-200 pt-3" onSubmit={(e: FormEvent) => { e.preventDefault(); submit.mutate(); }}>
              <h2 className="font-semibold">Submit cleanup</h2>
              <TextInput label="Cleanup photos (1-5, JPEG or PNG, max 10 MB each)" type="file" accept="image/jpeg,image/png" multiple onChange={(e) => pick(e.target.files)} />
              {fileError && <p role="alert" className="text-sm text-red-700">{fileError}</p>}
              <TextArea label="Notes (optional)" value={notes} onChange={(e) => setNotes(e.target.value)} maxLength={2000} />
              <p className="text-xs text-slate-700">Submitting is a claim. The incident is only resolved after a different officer verifies it.</p>
              <Button type="submit" disabled={files.length === 0 || submit.isPending}>{submit.isPending ? 'Uploading…' : 'Submit cleanup'}</Button>
              <ErrorLine e={submit.error} />
            </form>
          )}
          {canVerify && (
            <div className="border-t border-slate-200 pt-3">
              <h2 className="mb-2 font-semibold">Verify cleanup</h2>
              {isSubmitter ? (
                <p role="note" className="rounded-md bg-amber-50 p-2 text-sm text-amber-900">You submitted this cleanup, so another officer must verify it.</p>
              ) : (
                <form className="space-y-3" onSubmit={(e: FormEvent) => { e.preventDefault(); verify.mutate(); }}>
                  <fieldset className="flex gap-4 text-sm">
                    <legend className="mb-1 font-medium">Decision</legend>
                    <label><input type="radio" name="outcome" checked={outcome === 'verified'} onChange={() => setOutcome('verified')} /> Cleanup is acceptable (verified)</label>
                    <label><input type="radio" name="outcome" checked={outcome === 'rejected'} onChange={() => setOutcome('rejected')} /> Reject cleanup</label>
                  </fieldset>
                  <TextArea label={outcome === 'rejected' ? 'Reason (required)' : 'Notes (optional)'} value={vNotes} onChange={(e) => setVNotes(e.target.value)} required={outcome === 'rejected'} />
                  <Button type="submit" disabled={verify.isPending}>{outcome === 'verified' ? 'Verify and resolve' : 'Reject cleanup'}</Button>
                  <ErrorLine e={verify.error} />
                </form>
              )}
            </div>
          )}
        </CardBody>
      </Card>

      <Card>
        <CardHeader><h2 className="font-semibold">Cleanup submissions</h2></CardHeader>
        <CardBody className="space-y-4">
          {k.submissions.length === 0 && <p className="text-sm text-slate-600">No cleanup has been submitted yet.</p>}
          {k.submissions.map((s) => (
            <div key={s.id} className="space-y-2 text-sm">
              <p><strong>{s.submitted_by.name ?? 'Unknown'}</strong> · {fmtTime(s.submitted_at)}{s.notes ? ` - ${s.notes}` : ''}</p>
              <div className="flex flex-wrap gap-2">
                {s.photo_asset_ids.map((a, n) => <a key={a} href={`/api/v1/evidence/${a}`} target="_blank" rel="noreferrer"><img src={`/api/v1/evidence/${a}`} alt={`Cleanup photo ${n + 1}`} className="h-28 rounded border border-slate-300" /></a>)}
              </div>
              {k.verifications.filter((v) => v.submission_id === s.id).map((v) => (
                <p key={v.id} className={v.outcome === 'verified' ? 'text-emerald-800' : 'text-red-800'}>
                  {v.outcome === 'verified' ? 'Verified' : 'Rejected'} by {v.verified_by.name ?? 'unknown'} · {fmtTime(v.verified_at)}{v.notes ? ` - ${v.notes}` : ''}
                </p>
              ))}
            </div>
          ))}
        </CardBody>
      </Card>
    </div>
  );
}
