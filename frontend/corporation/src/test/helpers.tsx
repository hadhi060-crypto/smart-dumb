import { render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AuthProvider, setCsrfToken } from '@smartdump/shared';
import { vi } from 'vitest';
import { App } from '../App';

type Reply = { status: number; body?: unknown };
export type Handler = Reply | ((init: RequestInit | undefined, url: URL) => Reply);
export interface Call { method: string; path: string; body: unknown; headers: Record<string, string> }

/** Stub fetch. Keys are "METHOD /api/v1/path" (query ignored, exact match). Unmocked requests fail the test loudly. */
export function mockApi(routes: Record<string, Handler>) {
  const calls: Call[] = [];
  vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), 'http://localhost');
    const method = init?.method ?? 'GET';
    const body = init?.body instanceof FormData ? init.body : init?.body ? JSON.parse(String(init.body)) : null;
    calls.push({ method, path: url.pathname, body, headers: (init?.headers ?? {}) as Record<string, string> });
    const h = routes[`${method} ${url.pathname}`];
    if (!h) throw new Error(`Unmocked request: ${method} ${url.pathname}`);
    const { status, body: out } = typeof h === 'function' ? h(init, url) : h;
    return new Response(status === 204 ? null : JSON.stringify(out ?? null), { status, headers: { 'Content-Type': 'application/json' } });
  }));
  return calls;
}

export function renderApp(path = '/') {
  setCsrfToken(null);
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}><AuthProvider><MemoryRouter initialEntries={[path]}><App /></MemoryRouter></AuthProvider></QueryClientProvider>);
}

export const meOf = (id: string, name: string, permissions: string[], roles = ['municipal_officer']) => ({
  user: { id, email: `${name}@x.org`, display_name: name, is_active: true, roles }, permissions, csrf_token: 'csrf-1',
});
export const OFFICER_PERMS = ['incidents.view', 'incidents.manage', 'cases.manage', 'cases.assign', 'cases.submit_cleanup', 'cases.verify', 'evidence.view', 'reports.manage'];

export const incident = (over: Record<string, unknown> = {}) => ({
  id: 'inc-aaaaaaaa', title: 'Suspected dumping (simulation)', status: 'open', priority: 2, zone_id: null, location_id: 'loc1', lat: 12.9, lon: 77.5,
  first_event_at: '2026-12-14T10:15:30Z', last_event_at: '2026-12-14T10:15:30Z', source_types: ['simulation'], has_test_data: true, event_count: 1,
  created_at: '2026-12-14T10:16:00Z', ...over,
});
export const incidentDetail = (over: Record<string, unknown> = {}) => ({
  ...incident(),
  events: [{ id: 'e1', event_type: 'suspected_dumping', status: 'accepted', source_type: 'simulation', score: 0.72, started_at: '2026-12-14T10:15:30Z', is_test_data: true, is_manual: false }],
  history: [{ from: null, to: 'open', actor_id: 'u1', reason: 'Created from accepted AI event', at: '2026-12-14T10:16:00Z' }],
  cases: [], reports: [], ...over,
});
export const caseDetail = (over: Record<string, unknown> = {}) => ({
  id: 'case-bbbbbbbb', incident_id: 'inc-aaaaaaaa', status: 'assigned', assigned_to: 'u2', assigned_to_name: 'Omar', due_at: null,
  created_at: '2026-12-14T11:00:00Z', submissions: [], verifications: [], ...over,
});
