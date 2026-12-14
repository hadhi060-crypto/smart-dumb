import { createContext, useCallback, useContext, useMemo, type ReactNode } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, ApiError, setCsrfToken } from '../api/client';
import type { Me } from '../api/types';

interface AuthValue {
  me: Me | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  /** Cosmetic only: hiding UI is never security. The backend enforces every permission (INV-09). */
  can: (permission: string) => boolean;
}
const Ctx = createContext<AuthValue | null>(null);
const ME_KEY = ['me'] as const;

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const meQ = useQuery({
    queryKey: ME_KEY, retry: false, staleTime: 60_000,
    queryFn: async () => {
      try {
        const me = await api<Me>('/auth/me');
        setCsrfToken(me.csrf_token);
        return me;
      } catch (e) {
        if (e instanceof ApiError && e.status === 401) { setCsrfToken(null); return null; }
        throw e;
      }
    },
  });
  const loginM = useMutation({
    mutationFn: (v: { email: string; password: string }) => api<Me>('/auth/login', { method: 'POST', body: v }),
    onSuccess: (me) => { setCsrfToken(me.csrf_token); qc.setQueryData(ME_KEY, me); },
  });
  const logoutM = useMutation({
    mutationFn: () => api<void>('/auth/logout', { method: 'POST' }),
    onSettled: () => { setCsrfToken(null); qc.setQueryData(ME_KEY, null); qc.clear(); },
  });
  const login = useCallback(async (email: string, password: string) => { await loginM.mutateAsync({ email, password }); }, [loginM]);
  const logout = useCallback(async () => { await logoutM.mutateAsync(); }, [logoutM]);
  const me = meQ.data ?? null;
  const value = useMemo<AuthValue>(() => ({
    me, loading: meQ.isLoading, login, logout, can: (p) => !!me?.permissions.includes(p),
  }), [me, meQ.isLoading, login, logout]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAuth(): AuthValue {
  const v = useContext(Ctx);
  if (!v) throw new Error('useAuth must be used inside <AuthProvider>');
  return v;
}
