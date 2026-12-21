import { render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { vi } from 'vitest';
import { App } from '../App';

type Reply = { status: number; body?: unknown };
export interface Call { method: string; path: string; body: unknown }

export function mockApi(routes: Record<string, Reply>) {
  const calls: Call[] = [];
  vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), 'http://localhost');
    const method = init?.method ?? 'GET';
    calls.push({ method, path: url.pathname, body: init?.body instanceof FormData ? init.body : init?.body ? JSON.parse(String(init.body)) : null });
    const r = routes[`${method} ${url.pathname}`];
    if (!r) throw new Error(`Unmocked request: ${method} ${url.pathname}`);
    return new Response(JSON.stringify(r.body ?? null), { status: r.status, headers: { 'Content-Type': 'application/json' } });
  }));
  return calls;
}

export function renderApp(path = '/') {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}><MemoryRouter initialEntries={[path]}><App /></MemoryRouter></QueryClientProvider>);
}

/** The map needs a real click on tiles; tests place the pin through the "Use my location" button instead. */
export function mockGeolocation(lat = 12.9, lon = 77.5) {
  Object.defineProperty(navigator, 'geolocation', {
    configurable: true,
    value: { getCurrentPosition: (ok: (p: unknown) => void) => ok({ coords: { latitude: lat, longitude: lon } }) },
  });
}
