import { NavLink, Navigate, Route, Routes } from 'react-router-dom';
import { ReportPage } from './pages/ReportPage';
import { TrackPage } from './pages/TrackPage';
import { MapPage } from './pages/MapPage';

const link = ({ isActive }: { isActive: boolean }) =>
  `rounded px-3 py-2 text-sm font-medium ${isActive ? 'bg-emerald-800 text-white' : 'text-emerald-950 hover:bg-emerald-100'}`;

export function App() {
  return (
    <div className="mx-auto max-w-2xl p-4">
      <header className="mb-4 border-b border-slate-200 pb-3">
        <h1 className="text-xl font-semibold">SmartDump · Report waste</h1>
        <nav aria-label="Main" className="mt-2 flex gap-1">
          <NavLink to="/" end className={link}>Report</NavLink>
          <NavLink to="/track" className={link}>Track a report</NavLink>
          <NavLink to="/map" className={link}>Map</NavLink>
        </nav>
      </header>
      <main>
        <Routes>
          <Route path="/" element={<ReportPage />} />
          <Route path="/track" element={<TrackPage />} />
          <Route path="/track/:code" element={<TrackPage />} />
          <Route path="/map" element={<MapPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
      <footer className="mt-8 border-t border-slate-200 pt-3 text-xs text-slate-600">
        No account needed. Your contact details, if you give any, are seen only by municipal staff and are never shown publicly.
      </footer>
    </div>
  );
}
