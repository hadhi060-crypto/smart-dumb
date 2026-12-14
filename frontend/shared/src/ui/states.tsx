import type { ReactNode } from 'react';
import { ApiError } from '../api/client';

/** Every data view must render loading, empty and error states. */
export function Loading({ label = 'Loading…' }: { label?: string }) {
  return <div role="status" aria-live="polite" className="p-6 text-sm text-slate-600">{label}</div>;
}
export function Empty({ children }: { children: ReactNode }) {
  return <div className="p-8 text-center text-sm text-slate-600">{children}</div>;
}
export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const msg = error instanceof ApiError ? error.message : 'Something went wrong';
  return (
    <div role="alert" className="m-4 rounded-md border border-red-300 bg-red-50 p-4 text-sm text-red-900">
      <p className="font-semibold">Could not load data</p>
      <p>{msg}</p>
      {onRetry && <button onClick={onRetry} className="mt-2 underline">Try again</button>}
    </div>
  );
}
