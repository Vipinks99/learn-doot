import { vi } from 'vitest';

export interface MockResponse {
  status: number;
  body?: unknown;
  headers?: Record<string, string>;
}

type Handler = (url: string, init: RequestInit) => MockResponse | Promise<MockResponse>;

export function mockFetch(handler: Handler) {
  const calls: Array<{ url: string; init: RequestInit }> = [];
  const fn = vi.fn(async (input: RequestInfo | URL, init: RequestInit = {}) => {
    const url = String(input);
    calls.push({ url, init });
    const res = await handler(url, init);
    return new Response(res.status === 204 ? null : JSON.stringify(res.body ?? null), {
      status: res.status,
      headers: { 'Content-Type': 'application/json', ...res.headers },
    });
  });
  vi.stubGlobal('fetch', fn);
  return calls;
}

export const tokens = (n = 1) => ({
  access_token: `access-${n}`,
  token_type: 'Bearer',
  expires_in: 600,
  user: { id: 'u-1', email: 'asha@example.com', full_name: 'Asha Rao', email_verified: true },
});

export const errorBody = (code: string, message = code, details = {}) => ({
  error: { code, message, details, request_id: 'req-123' },
});
