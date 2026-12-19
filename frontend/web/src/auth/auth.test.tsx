import { act, cleanup, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom';
import { apiRequest } from '@/api/client';
import { errorBody, mockFetch, tokens } from '@/test/fetchMock';
import { AuthProvider, useAuth } from './AuthProvider';
import { RequireAuth, safeNext } from './RequireAuth';

afterEach(cleanup);

function Status() {
  const { state } = useAuth();
  return <p>{state.status === 'authenticated' ? `hello ${state.user.full_name}` : state.status}</p>;
}

describe('AuthProvider', () => {
  it('restores the session from the refresh cookie on load', async () => {
    mockFetch((url) => (url.endsWith('/token/refresh/') ? { status: 200, body: tokens() } : { status: 404 }));
    render(
      <AuthProvider>
        <Status />
      </AuthProvider>,
    );
    expect(screen.getByText('loading')).toBeTruthy();
    expect(await screen.findByText('hello Asha Rao')).toBeTruthy();
  });

  it('becomes anonymous when there is no session', async () => {
    mockFetch(() => ({ status: 401, body: errorBody('session_invalid') }));
    render(
      <AuthProvider>
        <Status />
      </AuthProvider>,
    );
    expect(await screen.findByText('anonymous')).toBeTruthy();
  });

  it('shares one refresh between concurrent 401 retries', async () => {
    let refreshes = 0;
    const calls = mockFetch((url, init) => {
      if (url.endsWith('/token/refresh/')) {
        refreshes += 1;
        return { status: 200, body: tokens(refreshes) };
      }
      const auth = (init.headers as Record<string, string>).Authorization;
      return auth === 'Bearer access-2' ? { status: 200, body: {} } : { status: 401, body: errorBody('token_invalid') };
    });
    render(
      <AuthProvider>
        <Status />
      </AuthProvider>,
    );
    await screen.findByText('hello Asha Rao'); // bootstrap refresh #1
    await act(async () => {
      await Promise.all([1, 2, 3].map(() => apiRequest('/auth/sessions/', { auth: true })));
    });
    expect(refreshes).toBe(2); // bootstrap + one shared refresh, not one per request
    expect(calls.filter((c) => c.url.endsWith('/sessions/'))).toHaveLength(6);
  });
});

describe('RequireAuth', () => {
  it('redirects anonymous users to sign in with a return path', async () => {
    mockFetch(() => ({ status: 401, body: errorBody('session_invalid') }));
    render(
      <AuthProvider>
        <MemoryRouter initialEntries={['/account/sessions?tab=1']}>
          <Routes>
            <Route path="/login" element={<LoginProbe />} />
            <Route path="/account/sessions" element={<RequireAuth>secret</RequireAuth>} />
          </Routes>
        </MemoryRouter>
      </AuthProvider>,
    );
    await waitFor(() => expect(screen.getByTestId('next').textContent).toBe('/account/sessions?tab=1'));
    expect(screen.queryByText('secret')).toBeNull();
  });

  it('only accepts same-app relative return paths', () => {
    expect(safeNext('/teacher')).toBe('/teacher');
    expect(safeNext('//evil.example')).toBe('/student');
    expect(safeNext('https://evil.example')).toBe('/student');
    expect(safeNext('/\\evil.example')).toBe('/student');
    expect(safeNext(null)).toBe('/student');
  });
});

function LoginProbe() {
  const next = new URLSearchParams(useLocation().search).get('next');
  return <p data-testid="next">{next}</p>;
}
