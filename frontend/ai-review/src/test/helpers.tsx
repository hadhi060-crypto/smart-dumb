import type { ReactElement } from 'react';
import { render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AuthProvider, setCsrfToken } from '@smartdump/shared';
import { App } from '../App';
import { vi } from 'vitest';

export type Route = { status: number; body?: unknown } | ((url: string, init?: RequestInit) => { status: number; body?: unknown });

/** Stub fetch with fixtures (same shapes as the real API; see contracts/examples). Unknown URLs fail the test loudly. */
export function mockApi(routes: Record<string, Route>) {
  const calls: { url: string; method: string }[] = [];
  vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = init?.method ?? 'GET';
    calls.push({ url, method });
    const key = Object.keys(routes).find((k) => url.startsWith(k.replace(/^(GET|POST) /, '')) && k.startsWith(method));
    if (!key) throw new Error(`Unmocked request: ${method} ${url}`);
    const r = routes[key]!;
    const { status, body } = typeof r === 'function' ? r(url, init) : r;
    return new Response(status === 204 ? null : JSON.stringify(body ?? null), { status, headers: { 'Content-Type': 'application/json' } });
  }));
  return calls;
}

export function renderApp(path = '/') {
  setCsrfToken(null);
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const ui: ReactElement = (
    <QueryClientProvider client={qc}><AuthProvider><MemoryRouter initialEntries={[path]}><App /></MemoryRouter></AuthProvider></QueryClientProvider>
  );
  return render(ui);
}

export const reviewerMe = {
  user: { id: 'u1', email: 'rev@x.org', display_name: 'Rita Reviewer', is_active: true, roles: ['ai_reviewer'] },
  permissions: ['events.view', 'events.review', 'evidence.view'], csrf_token: 'csrf-1',
};
export const citizenMe = { ...reviewerMe, user: { ...reviewerMe.user, roles: ['citizen'] }, permissions: ['reports.submit'] };

export const summary = (over: Record<string, unknown> = {}) => ({
  id: 'e1', event_type: 'suspected_dumping', status: 'pending_review', source_type: 'recorded_video',
  source_name: 'clip.mp4', score: 0.72, started_at: '2026-12-14T10:15:30Z', evidence_complete: false, is_manual: false, ...over,
});
export const detail = (over: Record<string, unknown> = {}) => ({
  ...summary(), ended_at: null, zone_id: null, track_refs: [], received_at: '2026-12-14T10:16:00Z', schema_version: '1.0',
  reasoning: [{ rule: 'debug_test_event', detail: 'DEBUG ONLY - not a real detection' }],
  run: { id: 'run-1', started_at: '2026-12-14T10:00:00Z', status: 'running', source_type: 'recorded_video' },
  model: { id: 'm1', name: 'yolov8n', version: '8.3', weights_sha256: 'a'.repeat(64) },
  source: { id: 's1', name: 'clip.mp4', source_type: 'recorded_video' },
  evidence: [], ...over,
});
