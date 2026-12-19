import { afterEach, describe, expect, it } from 'vitest';
import { ApiError, apiRequest, configureAuth } from './client';
import { errorBody, mockFetch } from '@/test/fetchMock';

afterEach(() => configureAuth(null));

describe('apiRequest', () => {
  it('sends JSON, credentials and the CSRF header', async () => {
    const calls = mockFetch(() => ({ status: 200, body: { ok: true } }));
    await apiRequest('/auth/login/', { method: 'POST', body: { a: 1 } });
    const { url, init } = calls[0]!;
    expect(url).toBe('/api/v1/auth/login/');
    expect(init.credentials).toBe('include');
    expect((init.headers as Record<string, string>)['X-Requested-With']).toBe('learndoot-web');
    expect(init.body).toBe('{"a":1}');
  });

  it('maps the platform error body to ApiError', async () => {
    mockFetch(() => ({ status: 401, body: errorBody('invalid_credentials', 'Nope') }));
    await expect(apiRequest('/x')).rejects.toMatchObject({
      status: 401,
      code: 'invalid_credentials',
      message: 'Nope',
      requestId: 'req-123',
    });
  });

  it('treats a non-JSON gateway error as service_unavailable', async () => {
    mockFetch(() => ({ status: 502, body: undefined }));
    const error = await apiRequest('/x').catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).code).toBe('service_unavailable');
  });

  it('retries an authenticated request once after refreshing', async () => {
    let token = 'stale';
    configureAuth({ getAccessToken: () => token, refresh: async () => (token = 'fresh') });
    const calls = mockFetch((_, init) => {
      const auth = (init.headers as Record<string, string>).Authorization;
      return auth === 'Bearer fresh' ? { status: 200, body: { ok: 1 } } : { status: 401, body: errorBody('token_invalid') };
    });
    await expect(apiRequest('/auth/sessions/', { auth: true })).resolves.toEqual({ ok: 1 });
    expect(calls).toHaveLength(2);
  });

  it('gives up when the refresh ends the session', async () => {
    configureAuth({ getAccessToken: () => 'stale', refresh: async () => null });
    const calls = mockFetch(() => ({ status: 401, body: errorBody('token_invalid') }));
    await expect(apiRequest('/auth/sessions/', { auth: true })).rejects.toMatchObject({ status: 401 });
    expect(calls).toHaveLength(1);
  });
});
