/** Fetch wrapper for the gateway's /api/v1 prefix with the platform error body. */

export interface ErrorBody {
  error: { code: string; message: string; details: Record<string, unknown>; request_id: string | null };
}

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly code: string,
    message: string,
    public readonly details: Record<string, unknown>,
    public readonly requestId: string | null,
  ) {
    super(message);
    this.name = 'ApiError';
  }

  /** Network failure or a non-JSON gateway error (e.g. a service returning 502). */
  static unavailable(requestId: string | null = null): ApiError {
    return new ApiError(0, 'service_unavailable', 'The service is unavailable. Try again shortly.', {}, requestId);
  }
}

const API_BASE = '/api/v1';
/** Required by Auth on cookie endpoints (CSRF defence, Auth LLD §4.2). Harmless elsewhere. */
const CSRF_HEADER = { 'X-Requested-With': 'learndoot-web' };

interface AuthHooks {
  getAccessToken: () => string | null;
  /** Obtain a fresh access token; resolves null when the session has ended. */
  refresh: () => Promise<string | null>;
}

let authHooks: AuthHooks | null = null;

export function configureAuth(hooks: AuthHooks | null): void {
  authHooks = hooks;
}

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE';
  body?: unknown;
  /** Send the in-memory access token and retry once after a refresh on 401. */
  auth?: boolean;
}

async function send<T>(path: string, { method = 'GET', body, auth = false }: RequestOptions, token: string | null): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json', ...CSRF_HEADER };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (auth && token) headers.Authorization = `Bearer ${token}`;

  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      credentials: 'include',
    });
  } catch {
    throw ApiError.unavailable();
  }

  const requestId = response.headers.get('X-Request-ID');
  if (response.status === 204) return undefined as T;
  const data: unknown = await response.json().catch(() => null);

  if (!response.ok) {
    const err = (data as ErrorBody | null)?.error;
    if (!err) throw new ApiError(response.status, 'service_unavailable', 'The service is unavailable. Try again shortly.', {}, requestId);
    throw new ApiError(response.status, err.code, err.message, err.details ?? {}, err.request_id ?? requestId);
  }
  return data as T;
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const token = options.auth ? (authHooks?.getAccessToken() ?? null) : null;
  try {
    return await send<T>(path, options, token);
  } catch (error) {
    const retryable = options.auth && authHooks && error instanceof ApiError && error.status === 401;
    if (!retryable) throw error;
    const fresh = await authHooks!.refresh();
    if (!fresh) throw error;
    return send<T>(path, options, fresh);
  }
}
