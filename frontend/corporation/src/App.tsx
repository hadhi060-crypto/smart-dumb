import type { ReactNode } from 'react';
import { Link, Navigate, NavLink, Route, Routes } from 'react-router-dom';
import { Button, LoginForm, Loading, useAuth } from '@smartdump/shared';
import { DashboardPage } from './pages/DashboardPage';
import { IncidentsPage } from './pages/IncidentsPage';
import { IncidentDetailPage } from './pages/IncidentDetailPage';
import { CasesPage } from './pages/CasesPage';
import { CaseDetailPage } from './pages/CaseDetailPage';
import { ReportsPage } from './pages/ReportsPage';

const link = ({ isActive }: { isActive: boolean }) =>
  `rounded px-2 py-1 text-sm ${isActive ? 'bg-slate-900 text-white' : 'text-slate-700 hover:bg-slate-200'}`;

function Shell({ children }: { children: ReactNode }) {
  const { me, logout, can } = useAuth();
  return (
    <div className="mx-auto max-w-6xl p-4">
      <header className="mb-4 flex flex-wrap items-center gap-3 border-b border-slate-200 pb-3">
        <Link to="/" className="text-lg font-semibold">SmartDump AI · Corporation</Link>
        {/* Role-based navigation is cosmetic; every API call is re-checked by the server (INV-09). */}
        <nav aria-label="Main" className="flex flex-wrap gap-1">
          <NavLink to="/" end className={link}>Overview</NavLink>
          <NavLink to="/incidents" className={link}>Incidents</NavLink>
          <NavLink to="/cases" className={link}>Cases</NavLink>
          {can('reports.manage') && <NavLink to="/reports" className={link}>Citizen reports</NavLink>}
        </nav>
        <div className="ml-auto flex items-center gap-3 text-sm">
          <span>{me?.user.display_name} <span className="text-slate-600">({me?.user.roles.join(', ')})</span></span>
          <Button variant="outline" size="sm" onClick={() => void logout()}>Sign out</Button>
        </div>
      </header>
      <main>{children}</main>
    </div>
  );
}

function Protected({ children }: { children: ReactNode }) {
  const { me, loading, can } = useAuth();
  if (loading) return <Loading label="Checking your session…" />;
  if (!me) return <Navigate to="/login" replace />;
  if (!can('incidents.view')) {
    return <Shell><div role="alert" className="rounded-md border border-amber-400 bg-amber-50 p-6">
      <h2 className="text-lg font-semibold">Access denied</h2>
      <p className="mt-1 text-sm">Your account has no municipal permissions. This dashboard is for municipal officers.</p></div></Shell>;
  }
  return <Shell>{children}</Shell>;
}

export function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginForm title="Corporation Dashboard" />} />
      <Route path="/" element={<Protected><DashboardPage /></Protected>} />
      <Route path="/incidents" element={<Protected><IncidentsPage /></Protected>} />
      <Route path="/incidents/:id" element={<Protected><IncidentDetailPage /></Protected>} />
      <Route path="/cases" element={<Protected><CasesPage /></Protected>} />
      <Route path="/cases/:id" element={<Protected><CaseDetailPage /></Protected>} />
      <Route path="/reports" element={<Protected><ReportsPage /></Protected>} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
