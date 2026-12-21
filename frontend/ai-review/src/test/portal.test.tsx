import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { citizenMe, detail, mockApi, renderApp, reviewerMe, summary } from './helpers';

afterEach(() => vi.unstubAllGlobals());
const err = (status: number, code: string, message: string) => ({ status, body: { error: { code, message, details: null } } });

describe('login', () => {
  it('shows the login form when there is no session', async () => {
    mockApi({ 'GET /api/v1/auth/me': err(401, 'not_authenticated', 'Authentication required') });
    renderApp('/');
    expect(await screen.findByRole('heading', { name: /ai review portal/i })).toBeInTheDocument();
    expect(screen.getByLabelText(/e-mail/i)).toBeInTheDocument();
  });

  it('signs in and lands on the queue; failure shows the API message', async () => {
    let loggedIn = false;
    mockApi({
      'GET /api/v1/auth/me': () => (loggedIn ? { status: 200, body: reviewerMe } : err(401, 'not_authenticated', 'x')),
      'POST /api/v1/auth/login': (_u, init) => {
        const b = JSON.parse(String(init?.body));
        if (b.password !== 'good-password') return err(401, 'invalid_credentials', 'Invalid e-mail or password');
        loggedIn = true; return { status: 200, body: reviewerMe };
      },
      'GET /api/v1/events': { status: 200, body: { items: [summary()], total: 1, limit: 20, offset: 0 } },
    });
    renderApp('/login');
    const u = userEvent.setup();
    await u.type(await screen.findByLabelText(/e-mail/i), 'rev@x.org');
    await u.type(screen.getByLabelText(/password/i), 'wrong');
    await u.click(screen.getByRole('button', { name: /sign in/i }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Invalid e-mail or password');
    await u.clear(screen.getByLabelText(/password/i));
    await u.type(screen.getByLabelText(/password/i), 'good-password');
    await u.click(screen.getByRole('button', { name: /sign in/i }));
    expect(await screen.findByText(/review queue/i)).toBeInTheDocument();
  });
});

describe('review queue states', () => {
  const me = { 'GET /api/v1/auth/me': { status: 200, body: reviewerMe } };

  it('loading state', async () => {
    mockApi({ ...me, 'GET /api/v1/events': () => { throw new Error('pending'); } });
    vi.stubGlobal('fetch', vi.fn((url: string) => String(url).includes('/auth/me')
      ? Promise.resolve(new Response(JSON.stringify(reviewerMe), { status: 200 })) : new Promise(() => {})));
    renderApp('/');
    expect(await screen.findByText(/loading review queue/i)).toBeInTheDocument();
  });

  it('empty state', async () => {
    mockApi({ ...me, 'GET /api/v1/events': { status: 200, body: { items: [], total: 0, limit: 20, offset: 0 } } });
    renderApp('/');
    expect(await screen.findByText(/no ai event candidates match/i)).toBeInTheDocument();
  });

  it('error state with retry', async () => {
    mockApi({ ...me, 'GET /api/v1/events': err(500, 'internal_error', 'Internal server error') });
    renderApp('/');
    expect(await screen.findByRole('alert')).toHaveTextContent(/could not load data/i);
    expect(screen.getByRole('button', { name: /try again/i })).toBeInTheDocument();
  });

  it('lists candidates with a source-type badge, status and a MODEL SCORE (never "probability")', async () => {
    mockApi({ ...me, 'GET /api/v1/events': { status: 200, body: { items: [
      summary({ id: 'a' }), summary({ id: 'b', source_type: 'simulation', source_name: 'staged.mp4' }), summary({ id: 'c', source_type: 'live_camera' })],
      total: 3, limit: 20, offset: 0 } } });
    renderApp('/');
    const badges = await screen.findAllByTestId('source-type-badge');
    expect(badges.map((b) => b.textContent)).toEqual(['RECORDED VIDEO', 'SIMULATION', 'LIVE CAMERA']);
    expect(screen.getAllByText(/model score 0\.72/i)).toHaveLength(3);
    expect(document.body.textContent?.toLowerCase()).not.toContain('probability');
    expect(screen.getAllByText(/evidence incomplete/i).length).toBeGreaterThan(0);
  });

  it('changing the source filter calls the API with that filter', async () => {
    const calls = mockApi({ ...me, 'GET /api/v1/events': { status: 200, body: { items: [], total: 0, limit: 20, offset: 0 } } });
    renderApp('/');
    await screen.findByText(/no ai event candidates/i);
    await userEvent.setup().selectOptions(screen.getByLabelText(/source type filter/i), 'simulation');
    await waitFor(() => expect(calls.some((c) => c.url.includes('source_type=simulation'))).toBe(true));
  });
});

describe('candidate detail', () => {
  it('shows provenance, reasoning and the candidate-not-incident notice', async () => {
    mockApi({ 'GET /api/v1/auth/me': { status: 200, body: reviewerMe }, 'GET /api/v1/events/e1': { status: 200, body: detail() } });
    renderApp('/events/e1');
    expect(await screen.findByText(/not a confirmed incident/i)).toBeInTheDocument();
    expect(screen.getByText('a'.repeat(64))).toBeInTheDocument();
    expect(screen.getByText(/debug only - not a real detection/i)).toBeInTheDocument();
    expect(screen.getAllByTestId('source-type-badge').length).toBeGreaterThan(0);
    expect(screen.getAllByText(/incomplete/i).length).toBeGreaterThan(0);
    expect(screen.getByText(/no evidence files are attached/i)).toBeInTheDocument();
  });

  it('404 and 403 from the API are shown, not swallowed', async () => {
    mockApi({ 'GET /api/v1/auth/me': { status: 200, body: reviewerMe }, 'GET /api/v1/events/zz': err(404, 'not_found', 'Event not found') });
    renderApp('/events/zz');
    expect(await screen.findByRole('alert')).toHaveTextContent(/event not found/i);
  });
});

describe('evidence viewer', () => {
  const ev = [
    { id: 'asset-clip', kind: 'clip', sha256: 'c'.repeat(64), size_bytes: 2048, captured_at: null },
    { id: 'asset-snap', kind: 'snapshot', sha256: 's'.repeat(64), size_bytes: 1024, captured_at: null },
  ];
  it('plays the clip and shows the snapshot via the audited endpoint, never a file path', async () => {
    mockApi({ 'GET /api/v1/auth/me': { status: 200, body: reviewerMe }, 'GET /api/v1/events/e1': { status: 200, body: detail({ evidence: ev, evidence_complete: true }) } });
    renderApp('/events/e1');
    const video = await screen.findByLabelText('Event clip') as HTMLVideoElement;
    expect(video.tagName).toBe('VIDEO');
    expect(video.getAttribute('src')).toBe('/api/v1/evidence/asset-clip');
    expect(screen.getByAltText('Event snapshot')).toHaveAttribute('src', '/api/v1/evidence/asset-snap');
    expect(screen.queryByText(/incomplete/i)).not.toBeInTheDocument();
  });

  it('a media load failure (e.g. integrity check 409) is reported, not hidden', async () => {
    mockApi({ 'GET /api/v1/auth/me': { status: 200, body: reviewerMe }, 'GET /api/v1/events/e1': { status: 200, body: detail({ evidence: [ev[1]], evidence_complete: true }) } });
    renderApp('/events/e1');
    const img = await screen.findByAltText('Event snapshot');
    img.dispatchEvent(new Event('error'));
    expect(await screen.findByRole('alert')).toHaveTextContent(/integrity|missing/i);
  });

  it('an incomplete package says so', async () => {
    mockApi({ 'GET /api/v1/auth/me': { status: 200, body: reviewerMe }, 'GET /api/v1/events/e1': { status: 200, body: detail({ evidence: [ev[1]], evidence_complete: false }) } });
    renderApp('/events/e1');
    expect(await screen.findByText(/evidence package is incomplete/i)).toBeInTheDocument();
  });
});

describe('access control (cosmetic layer; backend enforces independently)', () => {
  it('a non-reviewer sees Access denied and the events API is never called', async () => {
    const calls = mockApi({ 'GET /api/v1/auth/me': { status: 200, body: citizenMe } });
    renderApp('/');
    expect(await screen.findByRole('heading', { name: /access denied/i })).toBeInTheDocument();
    expect(calls.some((c) => c.url.includes('/events'))).toBe(false);
  });

  it('if the API answers 403 anyway, the detail page shows Access denied', async () => {
    mockApi({ 'GET /api/v1/auth/me': { status: 200, body: reviewerMe }, 'GET /api/v1/events/e1': err(403, 'forbidden', 'Missing permission') });
    renderApp('/events/e1');
    expect(await screen.findByRole('heading', { name: /access denied/i })).toBeInTheDocument();
  });
});
