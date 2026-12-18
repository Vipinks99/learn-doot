/** Thin fetch wrapper. All calls target the gateway's /api/v1 prefix. */
export class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly body: unknown,
    public readonly requestId: string | null,
  ) {
    super(`API request failed with status ${status}`);
  }
}

const API_BASE = '/api/v1';

export async function apiRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set('Accept', 'application/json');
  if (init.body !== undefined && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  const response = await fetch(`${API_BASE}${path}`, { ...init, headers, credentials: 'include' });
  const requestId = response.headers.get('X-Request-ID');
  const body: unknown = response.status === 204 ? null : await response.json().catch(() => null);

  if (!response.ok) throw new ApiError(response.status, body, requestId);
  return body as T;
}
