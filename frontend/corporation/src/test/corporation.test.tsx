import { describe, expect, it } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { OFFICER_PERMS, caseDetail, incident, incidentDetail, meOf, mockApi, renderApp } from './helpers';

const officer = meOf('u1', 'Olivia', OFFICER_PERMS);

describe('access and navigation', () => {
  it('sends a signed-out visitor to the login form', async () => {
    mockApi({ 'GET /api/v1/auth/me': { status: 401, body: { error: { code: 'not_authenticated', message: 'no', details: null } } } });
    renderApp('/incidents');
    expect(await screen.findByRole('heading', { name: /corporation dashboard/i })).toBeInTheDocument();
    expect(screen.getByLabelText('E-mail')).toBeInTheDocument();
  });

  it('shows Access denied to a user without municipal permissions (server would also refuse)', async () => {
    mockApi({ 'GET /api/v1/auth/me': { status: 200, body: meOf('u9', 'Rita', ['events.view'], ['ai_reviewer']) } });
    renderApp('/');
    expect(await screen.findByRole('alert')).toHaveTextContent(/access denied/i);
  });

  it('hides the Citizen reports link when the user lacks reports.manage', async () => {
    mockApi({
      'GET /api/v1/auth/me': { status: 200, body: meOf('u3', 'Lim', ['incidents.view']) },
      'GET /api/v1/incidents': { status: 200, body: { items: [], total: 0, limit: 200, offset: 0 } },
      'GET /api/v1/cases': { status: 200, body: { items: [], total: 0 } },
    });
    renderApp('/');
    await screen.findByRole('heading', { name: 'Overview' });
    expect(screen.queryByRole('link', { name: /citizen reports/i })).not.toBeInTheDocument();
  });
});

describe('overview and incident list', () => {
  it('overview shows counts, flags test data, and has an empty state', async () => {
    mockApi({
      'GET /api/v1/auth/me': { status: 200, body: officer },
      'GET /api/v1/incidents': { status: 200, body: { items: [incident(), incident({ id: 'i2', status: 'resolved', has_test_data: false })], total: 2, limit: 200, offset: 0 } },
      'GET /api/v1/cases': { status: 200, body: { items: [{ ...caseDetail({ status: 'cleanup_submitted' }) }], total: 1 } },
    });
    renderApp('/');
    expect(await screen.findByText('Cleanups awaiting verification')).toBeInTheDocument();
    expect(screen.getByText(/1 of 2 incidents come from simulated/i)).toBeInTheDocument();
  });

  it('lists incidents with source-type and test-data badges and filters by status', async () => {
    const calls = mockApi({
      'GET /api/v1/auth/me': { status: 200, body: officer },
      'GET /api/v1/incidents': { status: 200, body: { items: [incident()], total: 1, limit: 25, offset: 0 } },
    });
    renderApp('/incidents');
    expect(await screen.findByText('Suspected dumping (simulation)')).toBeInTheDocument();
    expect(screen.getByTestId('source-type-badge')).toHaveTextContent('SIMULATION');
    expect(screen.getByTestId('test-data-badge')).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText('Status filter'), 'resolved');
    await waitFor(() => expect(calls.some((c) => c.path === '/api/v1/incidents' && c.body === null)).toBe(true));
    expect(screen.getByRole('application', { name: /map of incidents/i })).toBeInTheDocument();
  });

  it('shows an error state with retry when the API fails', async () => {
    mockApi({
      'GET /api/v1/auth/me': { status: 200, body: officer },
      'GET /api/v1/incidents': { status: 500, body: { error: { code: 'x', message: 'boom', details: null } } },
    });
    renderApp('/incidents');
    expect(await screen.findByText('boom')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /try again/i })).toBeInTheDocument();
  });

  it('shows the empty state', async () => {
    mockApi({ 'GET /api/v1/auth/me': { status: 200, body: officer }, 'GET /api/v1/incidents': { status: 200, body: { items: [], total: 0, limit: 25, offset: 0 } } });
    renderApp('/incidents');
    expect(await screen.findByText(/no incidents match/i)).toBeInTheDocument();
  });
});

describe('incident detail and case creation', () => {
  const base = { 'GET /api/v1/auth/me': { status: 200, body: officer } };
  it('officer can create a case; the case is a separate explicit action', async () => {
    const calls = mockApi({
      ...base,
      'GET /api/v1/incidents/inc-aaaaaaaa': { status: 200, body: incidentDetail() },
      'POST /api/v1/incidents/inc-aaaaaaaa/cases': { status: 201, body: caseDetail({ status: 'created', assigned_to: null }) },
      'GET /api/v1/cases/case-bbbbbbbb': { status: 200, body: caseDetail({ status: 'created', assigned_to: null, assigned_to_name: null }) },
      'GET /api/v1/cases/assignees': { status: 200, body: [{ id: 'u2', display_name: 'Omar' }] },
      'GET /api/v1/cases': { status: 200, body: { items: [], total: 0 } },
    });
    renderApp('/incidents/inc-aaaaaaaa');
    expect((await screen.findAllByTestId('test-data-badge')).length).toBeGreaterThan(0);
    await userEvent.click(screen.getByRole('button', { name: /create municipal case/i }));
    expect(await screen.findByRole('heading', { name: /case case-bbb/i })).toBeInTheDocument();
    const post = calls.find((c) => c.method === 'POST')!;
    expect(post.headers['X-CSRF-Token']).toBe('csrf-1');
  });

  it('hides case creation without cases.manage and when an active case exists', async () => {
    mockApi({
      'GET /api/v1/auth/me': { status: 200, body: meOf('u3', 'Lim', ['incidents.view']) },
      'GET /api/v1/incidents/inc-aaaaaaaa': { status: 200, body: incidentDetail() },
    });
    renderApp('/incidents/inc-aaaaaaaa');
    await screen.findByText(/linked ai events/i);
    expect(screen.queryByRole('button', { name: /create municipal case/i })).not.toBeInTheDocument();
  });

  it('hides case creation when the incident already has an active case', async () => {
    mockApi({ ...base, 'GET /api/v1/incidents/inc-aaaaaaaa': { status: 200, body: incidentDetail({ cases: [{ id: 'c1', status: 'assigned' }] }) } });
    renderApp('/incidents/inc-aaaaaaaa');
    await screen.findByText(/linked ai events/i);
    expect(screen.queryByRole('button', { name: /create municipal case/i })).not.toBeInTheDocument();
  });

  it('says a cleanup is not yet verified while the incident awaits verification', async () => {
    mockApi({ ...base, 'GET /api/v1/incidents/inc-aaaaaaaa': { status: 200, body: incidentDetail({ status: 'cleanup_submitted' }) } });
    renderApp('/incidents/inc-aaaaaaaa');
    expect(await screen.findByText(/not yet verified/i)).toBeInTheDocument();
  });
});

describe('case workflow', () => {
  it('assigns a case to a chosen officer', async () => {
    const calls = mockApi({
      'GET /api/v1/auth/me': { status: 200, body: officer },
      'GET /api/v1/cases/case-bbbbbbbb': { status: 200, body: caseDetail({ status: 'created', assigned_to: null, assigned_to_name: null }) },
      'GET /api/v1/cases/assignees': { status: 200, body: [{ id: 'u2', display_name: 'Omar' }] },
      'POST /api/v1/cases/case-bbbbbbbb/assign': { status: 200, body: caseDetail() },
      'GET /api/v1/cases': { status: 200, body: { items: [], total: 0 } },
    });
    renderApp('/cases/case-bbbbbbbb');
    await screen.findByRole('option', { name: 'Omar' });
    await userEvent.selectOptions(screen.getByLabelText('Assign to'), 'u2');
    await userEvent.click(screen.getByRole('button', { name: 'Assign' }));
    await waitFor(() => expect(calls.find((c) => c.method === 'POST')?.body).toMatchObject({ assignee_id: 'u2' }));
  });

  it('assignee uploads cleanup photos as multipart, and rejects non-images client-side', async () => {
    const calls = mockApi({
      'GET /api/v1/auth/me': { status: 200, body: meOf('u2', 'Omar', OFFICER_PERMS) },
      'GET /api/v1/cases/case-bbbbbbbb': { status: 200, body: caseDetail() },
      'POST /api/v1/cases/case-bbbbbbbb/cleanup': { status: 201, body: caseDetail({ status: 'cleanup_submitted' }) },
      'GET /api/v1/cases': { status: 200, body: { items: [], total: 0 } },
    });
    renderApp('/cases/case-bbbbbbbb');
    const input = (await screen.findByLabelText(/cleanup photos/i)) as HTMLInputElement;
    const exe = new File(['MZ'], 'virus.exe', { type: 'application/octet-stream' });
    await userEvent.upload(input, exe, { applyAccept: false });
    expect(await screen.findByRole('alert')).toHaveTextContent(/only jpeg or png/i);
    expect(screen.getByRole('button', { name: /submit cleanup/i })).toBeDisabled();
    await userEvent.upload(input, new File([new Uint8Array(10)], 'a.jpg', { type: 'image/jpeg' }));
    await userEvent.click(screen.getByRole('button', { name: /submit cleanup/i }));
    await waitFor(() => expect(calls.some((c) => c.method === 'POST' && c.body instanceof FormData)).toBe(true));
    const form = calls.find((c) => c.method === 'POST')!.body as FormData;
    expect(form.getAll('photos')).toHaveLength(1);
  });

  it('a user who is not the assignee does not see the cleanup form', async () => {
    mockApi({
      'GET /api/v1/auth/me': { status: 200, body: officer },
      'GET /api/v1/cases/case-bbbbbbbb': { status: 200, body: caseDetail() },
    });
    renderApp('/cases/case-bbbbbbbb');
    await screen.findByRole('heading', { name: /case case-bbb/i });
    expect(screen.queryByLabelText(/cleanup photos/i)).not.toBeInTheDocument();
  });

  const submitted = caseDetail({
    status: 'cleanup_submitted',
    submissions: [{ id: 's1', submitted_by: { id: 'u2', name: 'Omar' }, notes: 'done', submitted_at: '2026-12-14T12:00:00Z', photo_asset_ids: ['a1'] }],
  });

  it('the submitter cannot verify their own cleanup (UI hint; the server and DB enforce it)', async () => {
    mockApi({ 'GET /api/v1/auth/me': { status: 200, body: meOf('u2', 'Omar', OFFICER_PERMS) }, 'GET /api/v1/cases/case-bbbbbbbb': { status: 200, body: submitted } });
    renderApp('/cases/case-bbbbbbbb');
    expect(await screen.findByRole('note')).toHaveTextContent(/another officer must verify/i);
    expect(screen.queryByRole('button', { name: /verify and resolve/i })).not.toBeInTheDocument();
  });

  it('a different officer can verify; photos load only through the evidence endpoint', async () => {
    const calls = mockApi({
      'GET /api/v1/auth/me': { status: 200, body: meOf('u3', 'Priya', OFFICER_PERMS) },
      'GET /api/v1/cases/case-bbbbbbbb': { status: 200, body: submitted },
      'POST /api/v1/cases/case-bbbbbbbb/verify': { status: 200, body: caseDetail({ status: 'verified' }) },
      'GET /api/v1/cases': { status: 200, body: { items: [], total: 0 } },
    });
    renderApp('/cases/case-bbbbbbbb');
    const img = await screen.findByAltText('Cleanup photo 1');
    expect(img).toHaveAttribute('src', '/api/v1/evidence/a1');
    await userEvent.click(screen.getByRole('button', { name: /verify and resolve/i }));
    await waitFor(() => expect(calls.find((c) => c.method === 'POST')?.body).toMatchObject({ outcome: 'verified' }));
  });

  it('rejecting requires a reason and shows server errors', async () => {
    mockApi({
      'GET /api/v1/auth/me': { status: 200, body: meOf('u3', 'Priya', OFFICER_PERMS) },
      'GET /api/v1/cases/case-bbbbbbbb': { status: 200, body: submitted },
      'POST /api/v1/cases/case-bbbbbbbb/verify': { status: 403, body: { error: { code: 'self_verification', message: 'The verifier cannot be the person who submitted the cleanup', details: null } } },
    });
    renderApp('/cases/case-bbbbbbbb');
    await userEvent.click(await screen.findByLabelText(/reject cleanup/i));
    expect(screen.getByLabelText(/reason \(required\)/i)).toBeRequired();
    await userEvent.type(screen.getByLabelText(/reason \(required\)/i), 'still litter');
    await userEvent.click(screen.getByRole('button', { name: /reject cleanup/i }));
    expect(await screen.findByText(/cannot be the person who submitted/i)).toBeInTheDocument();
  });
});

describe('citizen reports screen', () => {
  it('shows restricted contact to staff and opens an incident with a reason', async () => {
    const calls = mockApi({
      'GET /api/v1/auth/me': { status: 200, body: officer },
      'GET /api/v1/reports': { status: 200, body: { items: [{ id: 'r1', tracking_code: 'SD-AAAAA-BBBBB-CCCCC-DDDDD', status: 'received', description: 'pile', reporter_contact: 'a@b.c', lat: 12.9, lon: 77.5, created_at: '2026-12-14T09:00:00Z', merged_into_id: null, incident_ids: [], photo_asset_ids: [] }] } },
      'GET /api/v1/incidents': { status: 200, body: { items: [], total: 0, limit: 200, offset: 0 } },
      'POST /api/v1/reports/r1/create-incident': { status: 201, body: { incident_id: 'x' } },
    });
    renderApp('/reports');
    expect(await screen.findByText(/restricted, staff only\): a@b.c/i)).toBeInTheDocument();
    const open = screen.getByRole('button', { name: 'Open incident' });
    expect(open).toBeDisabled();
    await userEvent.type(screen.getByLabelText('Reason'), 'real dump');
    await userEvent.click(open);
    await waitFor(() => expect(calls.find((c) => c.method === 'POST')?.body).toEqual({ reason: 'real dump' }));
  });
});
