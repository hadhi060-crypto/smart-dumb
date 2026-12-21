import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api, Card, CardBody, CardHeader, ErrorState, Loading, type CaseList, type IncidentList, type IncidentStatus } from '@smartdump/shared';
import { INCIDENT_COLOR, incidentLabel } from '../components/badges';

const ORDER: IncidentStatus[] = ['open', 'reopened', 'in_progress', 'cleanup_submitted', 'resolved', 'closed_invalid'];

function Stat({ label, value, to }: { label: string; value: number; to: string }) {
  return (
    <Link to={to} className="block rounded-lg border border-slate-200 bg-white p-4 shadow-sm hover:bg-slate-50">
      <div className="text-3xl font-semibold">{value}</div>
      <div className="text-sm text-slate-700">{label}</div>
    </Link>
  );
}

export function DashboardPage() {
  const inc = useQuery({ queryKey: ['incidents', 'all'], queryFn: () => api<IncidentList>('/incidents?limit=200') });
  const cases = useQuery({ queryKey: ['cases', 'all'], queryFn: () => api<CaseList>('/cases?limit=200') });
  if (inc.isLoading || cases.isLoading) return <Loading label="Loading overview…" />;
  if (inc.isError) return <ErrorState error={inc.error} onRetry={() => void inc.refetch()} />;
  if (cases.isError) return <ErrorState error={cases.error} onRetry={() => void cases.refetch()} />;
  const items = inc.data!.items;
  const count = (s: IncidentStatus) => items.filter((i) => i.status === s).length;
  const data = ORDER.map((s) => ({ status: s, name: incidentLabel(s).split(' - ')[0]!, count: count(s) }));
  const awaiting = cases.data!.items.filter((c) => c.status === 'cleanup_submitted').length;
  const unassigned = cases.data!.items.filter((c) => c.status === 'created' || c.status === 'rejected_cleanup').length;
  const testCount = items.filter((i) => i.has_test_data).length;
  return (
    <div className="space-y-4">
      <h1 className="text-lg font-semibold">Overview</h1>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Open or reopened incidents" value={count('open') + count('reopened')} to="/incidents" />
        <Stat label="Cases needing assignment" value={unassigned} to="/cases" />
        <Stat label="Cleanups awaiting verification" value={awaiting} to="/cases" />
        <Stat label="Resolved (verified)" value={count('resolved')} to="/incidents" />
      </div>
      {testCount > 0 && <p className="rounded-md bg-amber-50 p-2 text-sm text-amber-900">{testCount} of {items.length} incidents come from simulated / test data.</p>}
      <Card>
        <CardHeader><h2 className="font-semibold">Incidents by status</h2></CardHeader>
        <CardBody>
          {items.length === 0 ? <p className="text-sm text-slate-600">No incidents yet. They appear after a reviewer accepts an AI event or a citizen report is opened as an incident.</p> : (
            <div style={{ width: '100%', height: 260 }} role="img" aria-label={`Bar chart of incidents by status: ${data.map((d) => `${d.name} ${d.count}`).join(', ')}`}>
              <ResponsiveContainer>
                <BarChart data={data}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="name" fontSize={12} />
                  <YAxis allowDecimals={false} />
                  <Tooltip />
                  <Bar dataKey="count" name="Incidents">{data.map((d) => <Cell key={d.status} fill={INCIDENT_COLOR[d.status as IncidentStatus]} />)}</Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </CardBody>
      </Card>
    </div>
  );
}
