import { useState } from 'react';
import type { EvidenceMeta } from '@smartdump/shared';

/**
 * Evidence is only ever loaded through /api/v1/evidence/<id>: the backend checks permission, verifies the SHA-256
 * and writes an audit row. The browser never sees a file path. If the integrity check fails (HTTP 409) the media
 * element errors and we say so instead of showing a broken box.
 */
export function EvidenceViewer({ item }: { item: EvidenceMeta }) {
  const [failed, setFailed] = useState(false);
  const src = `/api/v1/evidence/${item.id}`;
  const label = item.kind === 'clip' ? 'Event clip' : 'Event snapshot';
  return (
    <figure className="space-y-1">
      <figcaption className="text-sm font-medium">{label}</figcaption>
      {failed ? (
        <p role="alert" className="rounded-md border border-red-300 bg-red-50 p-3 text-sm text-red-900">
          This {item.kind} could not be loaded. It may be missing, or it failed its integrity (SHA-256) check and was withheld.
          The attempt has been logged.
        </p>
      ) : item.kind === 'clip' ? (
        <video src={src} controls preload="metadata" aria-label={label} onError={() => setFailed(true)} className="max-h-96 w-full rounded-md bg-black" />
      ) : (
        <img src={src} alt={label} onError={() => setFailed(true)} className="max-h-96 rounded-md border border-slate-200" />
      )}
      <p className="text-xs text-slate-500">{(item.size_bytes / 1024).toFixed(1)} KB · SHA-256 <code>{item.sha256.slice(0, 16)}…</code> (verified on every view)</p>
    </figure>
  );
}
