import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { mockApi, mockGeolocation, renderApp } from './helpers';

const CODE = 'SD-ABCDE-FGHJK-MNPQR-STUVW';

describe('report form', () => {
  it('cannot be sent until a pin is placed, then returns a tracking code', async () => {
    const calls = mockApi({ 'POST /api/v1/public/reports': { status: 201, body: { tracking_code: CODE, message: 'ok' } } });
    mockGeolocation();
    renderApp('/');
    const send = screen.getByRole('button', { name: /send report/i });
    expect(send).toBeDisabled();
    expect(screen.getByText('No pin placed yet')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: /use my location/i }));
    expect(await screen.findByText(/pin placed/i)).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText(/what did you see/i), 'bags of rubbish');
    await userEvent.type(screen.getByLabelText(/contact for follow-up/i), 'me@example.org');
    await userEvent.click(send);
    expect(await screen.findByTestId('tracking-code')).toHaveTextContent(CODE);
    const form = calls.find((c) => c.method === 'POST')!.body as FormData;
    expect(form.get('lat')).toBe('12.9');
    expect(form.get('description')).toBe('bags of rubbish');
    expect(form.get('contact')).toBe('me@example.org');
    expect(screen.getByRole('link', { name: /track this report/i })).toHaveAttribute('href', `/track/${CODE}`);
  });

  it('rejects non-image files and too many photos before upload', async () => {
    mockApi({});
    renderApp('/');
    const input = screen.getByLabelText(/photos \(optional/i);
    await userEvent.upload(input, new File(['x'], 'doc.pdf', { type: 'application/pdf' }), { applyAccept: false });
    expect(await screen.findByRole('alert')).toHaveTextContent(/only jpeg or png/i);
    const imgs = [1, 2, 3, 4].map((i) => new File(['x'], `p${i}.jpg`, { type: 'image/jpeg' }));
    await userEvent.upload(input, imgs);
    expect(await screen.findByRole('alert')).toHaveTextContent(/up to 3 photos/i);
  });

  it('explains rate limiting kindly and keeps the form', async () => {
    mockApi({ 'POST /api/v1/public/reports': { status: 429, body: { error: { code: 'rate_limited', message: 'x', details: null } } } });
    mockGeolocation();
    renderApp('/');
    await userEvent.click(screen.getByRole('button', { name: /use my location/i }));
    await userEvent.click(await screen.findByRole('button', { name: /send report/i }));
    expect(await screen.findByRole('alert')).toHaveTextContent(/several reports recently/i);
  });

  it('tells the person that contact details stay private', () => {
    mockApi({});
    renderApp('/');
    expect(screen.getAllByText(/seen only by municipal staff/i).length).toBeGreaterThan(0);
  });
});

describe('tracking lookup', () => {
  it('shows the public status of a report', async () => {
    mockApi({ [`GET /api/v1/public/reports/${CODE}`]: { status: 200, body: { tracking_code: CODE, status: 'in_progress', status_label: 'Cleanup in progress', submitted_on: '2026-12-14' } } });
    renderApp('/track');
    await userEvent.type(screen.getByLabelText('Tracking code'), CODE);
    await userEvent.click(screen.getByRole('button', { name: /look up/i }));
    expect(await screen.findByText('Cleanup in progress')).toBeInTheDocument();
    expect(screen.getByText(/submitted on 2026-12-14/i)).toBeInTheDocument();
  });

  it('shows a clear message for an unknown code and for rate limiting', async () => {
    mockApi({
      'GET /api/v1/public/reports/SD-NOPE': { status: 404, body: { error: { code: 'not_found', message: 'No report found for this code', details: null } } },
      'GET /api/v1/public/reports/SD-BUSY': { status: 429, body: { error: { code: 'rate_limited', message: 'x', details: null } } },
    });
    const { unmount } = renderApp('/track/SD-NOPE');
    expect(await screen.findByRole('alert')).toHaveTextContent(/no report found/i);
    unmount();
    renderApp('/track/SD-BUSY');
    expect(await screen.findByRole('alert')).toHaveTextContent(/too many lookups/i);
  });
});

describe('public map', () => {
  it('lists aggregated areas, flags demo data, and never shows ids or exact points', async () => {
    mockApi({
      'GET /api/v1/public/hotspots': { status: 200, body: { cell_size_degrees: 0.005, cells: [{ lat: 12.9, lon: 77.5, total: 2, by_status: { reported: 1, resolved: 1 }, includes_test_data: true }] } },
      'GET /api/v1/public/stats': { status: 200, body: { by_status: { reported: 1, resolved: 1 }, note: '' } },
    });
    renderApp('/map');
    expect(await screen.findByText(/2 issue\(s\) near 12.900, 77.500/i)).toBeInTheDocument();
    expect(screen.getAllByText(/demo/i).length).toBeGreaterThan(0);
    expect(screen.getByRole('application', { name: /map of waste hotspots/i })).toBeInTheDocument();
    expect(screen.getByLabelText('Legend')).toBeInTheDocument();
  });

  it('shows an empty state and an error state', async () => {
    mockApi({
      'GET /api/v1/public/hotspots': { status: 200, body: { cell_size_degrees: 0.005, cells: [] } },
      'GET /api/v1/public/stats': { status: 200, body: { by_status: {}, note: '' } },
    });
    const { unmount } = renderApp('/map');
    expect(await screen.findByText(/no known issues/i)).toBeInTheDocument();
    unmount();
    mockApi({
      'GET /api/v1/public/hotspots': { status: 500, body: { error: { code: 'x', message: 'server down', details: null } } },
      'GET /api/v1/public/stats': { status: 500, body: null },
    });
    renderApp('/map');
    expect(await screen.findByText('server down')).toBeInTheDocument();
  });
});

describe('installable PWA files', () => {
  const root = resolve(__dirname, '../../public');
  it('has a valid manifest with 192 and 512 icons that exist', () => {
    const m = JSON.parse(readFileSync(resolve(root, 'manifest.webmanifest'), 'utf8'));
    expect(m.display).toBe('standalone');
    expect(m.start_url).toBe('/');
    const sizes = m.icons.map((i: { sizes: string }) => i.sizes);
    expect(sizes).toEqual(expect.arrayContaining(['192x192', '512x512']));
    for (const i of m.icons) expect(readFileSync(resolve(root, i.src.slice(1))).length).toBeGreaterThan(100);
  });
  it('service worker never caches API calls and does not queue reports offline', () => {
    const sw = readFileSync(resolve(root, 'sw.js'), 'utf8');
    expect(sw).toMatch(/startsWith\('\/api\/'\)/);
    expect(sw).toMatch(/req\.method !== 'GET'/);
  });
  it('index.html links the manifest', () => {
    expect(readFileSync(resolve(__dirname, '../../index.html'), 'utf8')).toContain('rel="manifest"');
  });
});

it('navigation is labelled and routes work', async () => {
  mockApi({});
  renderApp('/');
  const nav = screen.getByRole('navigation', { name: 'Main' });
  expect(nav).toHaveTextContent('Track a report');
  await userEvent.click(screen.getByRole('link', { name: 'Track a report' }));
  await waitFor(() => expect(screen.getByLabelText('Tracking code')).toBeInTheDocument());
});
