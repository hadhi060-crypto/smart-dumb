import { useState, type FormEvent } from 'react';
import { Navigate, useNavigate } from 'react-router-dom';
import { ApiError } from '../api/client';
import { useAuth } from './AuthContext';
import { Button } from '../ui/button';
import { Card, CardBody } from '../ui/card';
import { TextInput } from '../ui/field';

/** Shared staff sign-in form (used by the corporation dashboard). The server decides who gets in. */
export function LoginForm({ title }: { title: string }) {
  const { me, login } = useAuth();
  const nav = useNavigate();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  if (me) return <Navigate to="/" replace />;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true); setError(null);
    try { await login(email, password); nav('/'); }
    catch (err) { setError(err instanceof ApiError && err.status === 429 ? 'Too many attempts. Wait a minute and try again.' : err instanceof ApiError ? err.message : 'Login failed'); }
    finally { setBusy(false); }
  }
  return (
    <div className="mx-auto mt-24 max-w-sm p-4">
      <Card>
        <CardBody>
          <h1 className="mb-4 text-xl font-semibold">{title}</h1>
          <form onSubmit={(e) => void submit(e)} className="space-y-3">
            <TextInput label="E-mail" type="email" required autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} />
            <TextInput label="Password" type="password" required autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
            {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
            <Button type="submit" disabled={busy} className="w-full">{busy ? 'Signing in…' : 'Sign in'}</Button>
          </form>
        </CardBody>
      </Card>
    </div>
  );
}
