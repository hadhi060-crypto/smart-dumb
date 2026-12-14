import { useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { useMutation } from '@tanstack/react-query';
import { api, ApiError, Button, Card, CardBody, MapView, TextArea, TextInput } from '@smartdump/shared';

const MAX_BYTES = 10 * 1024 * 1024;

export function ReportPage() {
  const [pos, setPos] = useState<{ lat: number; lon: number } | null>(null);
  const [desc, setDesc] = useState('');
  const [contact, setContact] = useState('');
  const [files, setFiles] = useState<File[]>([]);
  const [fileError, setFileError] = useState<string | null>(null);
  const [locError, setLocError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const online = typeof navigator === 'undefined' ? true : navigator.onLine;

  const send = useMutation({
    mutationFn: () => {
      const form = new FormData();
      form.append('lat', String(pos!.lat)); form.append('lon', String(pos!.lon));
      if (desc.trim()) form.append('description', desc.trim());
      if (contact.trim()) form.append('contact', contact.trim());
      files.forEach((f) => form.append('photos', f));
      return api<{ tracking_code: string; message: string }>('/public/reports', { method: 'POST', form });
    },
  });

  function pickFiles(list: FileList | null) {
    const arr = Array.from(list ?? []);
    setFileError(null);
    if (arr.length > 3) return setFileError('You can add up to 3 photos.');
    const bad = arr.find((f) => !['image/jpeg', 'image/png'].includes(f.type) || f.size > MAX_BYTES);
    if (bad) return setFileError(`${bad.name}: only JPEG or PNG photos up to 10 MB are accepted.`);
    setFiles(arr);
  }
  function locate() {
    setLocError(null);
    if (!navigator.geolocation) return setLocError('Your device cannot share its location. Tap the map instead.');
    navigator.geolocation.getCurrentPosition(
      (p) => setPos({ lat: p.coords.latitude, lon: p.coords.longitude }),
      () => setLocError('Could not get your location. Tap the map to place the pin instead.'),
    );
  }
  const onSubmit = (e: FormEvent) => { e.preventDefault(); if (pos) send.mutate(); };

  if (send.isSuccess) {
    const code = send.data.tracking_code;
    return (
      <Card><CardBody className="space-y-3">
        <h2 className="text-lg font-semibold">Thank you - your report was received</h2>
        <p className="text-sm">Keep this tracking code. It is the only way to follow your report, and we cannot look it up for you.</p>
        <p className="rounded-md bg-emerald-50 p-3 text-center font-mono text-xl font-bold tracking-wide" data-testid="tracking-code">{code}</p>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" onClick={() => { void navigator.clipboard?.writeText(code); setCopied(true); }}>{copied ? 'Copied' : 'Copy code'}</Button>
          <Button asChild><Link to={`/track/${code}`}>Track this report</Link></Button>
        </div>
      </CardBody></Card>
    );
  }

  const rateLimited = send.error instanceof ApiError && send.error.status === 429;
  return (
    <form onSubmit={onSubmit} className="space-y-4" noValidate>
      {!online && <p role="alert" className="rounded-md bg-amber-50 p-2 text-sm text-amber-900">You are offline. Reports cannot be saved offline - please send it when you are connected.</p>}
      <Card><CardBody className="space-y-3">
        <h2 className="font-semibold">1. Where is the waste?</h2>
        <p className="text-sm text-slate-700">Tap the map to drop a pin, or use your current location.</p>
        <MapView ariaLabel="Map - tap to place the report pin" picked={pos} onPick={setPos} height={280} />
        <div className="flex flex-wrap items-center gap-2">
          <Button type="button" variant="outline" onClick={locate}>Use my location</Button>
          <span className="text-sm" aria-live="polite">{pos ? `Pin placed (${pos.lat.toFixed(5)}, ${pos.lon.toFixed(5)})` : 'No pin placed yet'}</span>
        </div>
        {locError && <p role="alert" className="text-sm text-red-700">{locError}</p>}
      </CardBody></Card>

      <Card><CardBody className="space-y-3">
        <h2 className="font-semibold">2. Tell us more</h2>
        <TextArea label="What did you see? (optional)" value={desc} onChange={(e) => setDesc(e.target.value)} maxLength={1000} hint="Please do not include names or number plates." />
        <TextInput label="Photos (optional, up to 3)" type="file" accept="image/jpeg,image/png" multiple onChange={(e) => pickFiles(e.target.files)}
          hint="Do not photograph people. Location data inside photos is removed." />
        {fileError && <p role="alert" className="text-sm text-red-700">{fileError}</p>}
        <TextInput label="Contact for follow-up (optional)" value={contact} onChange={(e) => setContact(e.target.value)} maxLength={200} autoComplete="off"
          hint="Seen only by municipal staff. Never shown publicly." />
      </CardBody></Card>

      {!pos && <p className="text-sm text-slate-700">Place the pin on the map to enable sending.</p>}
      {send.isError && <p role="alert" className="text-sm text-red-700">{rateLimited ? 'You have sent several reports recently. Please try again later.' : send.error instanceof ApiError ? send.error.message : 'Could not send the report. Please try again.'}</p>}
      <Button type="submit" disabled={!pos || send.isPending || !online} className="w-full">{send.isPending ? 'Sending…' : 'Send report'}</Button>
    </form>
  );
}
