import { Link, Navigate, Route, Routes } from 'react-router-dom';
import { Button, Loading, useAuth } from '@smartdump/shared';
import { LoginPage } from './pages/LoginPage';
import { QueuePage } from './pages/QueuePage';
import { EventDetailPage } from './pages/EventDetailPage';
import { AccessDenied } from './components/AccessDenied';
import type { ReactNode } from 'react';

function Shell({ children }: { children: ReactNode }) {
  const { me, logout } = useAuth();
  return (
    <div className="mx-auto max-w-5xl p-4">
      <header className="mb-4 flex items-center justify-between border-b border-slate-200 pb-3">
        <Link to="/" className="text-lg font-semibold">SmartDump AI · AI Review Portal</Link>
        <div className="flex items-center gap-3 text-sm">
          <span>{me?.user.display_name} <span className="text-slate-500">({me?.user.roles.join(', ')})</span></span>
          <Button variant="outline" size="sm" onClick={() => void logout()}>Sign out</Button>
        </div>
      </header>
      <main>{children}</main>
    </div>
  );
}

/** UI gate is cosmetic: the API independently returns 403 to anyone without `events.view` (INV-09). */
function Protected({ children }: { children: ReactNode }) {
  const { me, loading, can } = useAuth();
  if (loading) return <Loading label="Checking your session…" />;
  if (!me) return <Navigate to="/login" replace />;
  if (!can('events.view')) return <Shell><AccessDenied /></Shell>;
  return <Shell>{children}</Shell>;
}

export function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/" element={<Protected><QueuePage /></Protected>} />
      <Route path="/events/:id" element={<Protected><EventDetailPage /></Protected>} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
