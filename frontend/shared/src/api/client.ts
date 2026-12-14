/** Thin fetch wrapper for the backend REST API. The UI never decides anything: it only renders what the API returns. */
export interface ApiErrorBody { error: { code: string; message: string; details: unknown } }

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string, public details: unknown = null) {
    super(message);
    this.name = 'ApiError';
  }
}

let csrfToken: string | null = null;
export const setCsrfToken = (t: string | null): void => { csrfToken = t; };

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'DELETE'; body?: unknown;
  /** multipart upload (photos). The browser sets the boundary header itself. */
  form?: FormData; signal?: AbortSignal;
}

export async function api<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const method = opts.method ?? 'GET';
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (opts.body !== undefined && !opts.form) headers['Content-Type'] = 'application/json';
  if (method !== 'GET' && csrfToken) headers['X-CSRF-Token'] = csrfToken;

  let res: Response;
  try {
    res = await fetch(`/api/v1${path}`, {
      method, headers, credentials: 'same-origin', signal: opts.signal ?? null,
      body: opts.form ?? (opts.body === undefined ? null : JSON.stringify(opts.body)),
    });
  } catch {
    throw new ApiError(0, 'network_error', 'Cannot reach the server');
  }
  if (res.status === 204) return undefined as T;
  const data: unknown = await res.json().catch(() => null);
  if (!res.ok) {
    const e = (data as ApiErrorBody | null)?.error;
    throw new ApiError(res.status, e?.code ?? 'error', e?.message ?? res.statusText, e?.details ?? null);
  }
  return data as T;
}
