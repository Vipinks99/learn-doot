import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { ApiError, configureAuth } from '@/api/client';
import { authApi, type AuthUser, type TokenResponse } from './api';

type AuthState =
  | { status: 'loading'; user: null }
  | { status: 'anonymous'; user: null }
  | { status: 'authenticated'; user: AuthUser };

interface AuthContextValue {
  state: AuthState;
  login: (email: string, password: string) => Promise<AuthUser>;
  logout: () => Promise<void>;
  logoutAll: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

/** Refresh this long before the access token expires. */
const REFRESH_LEAD_SECONDS = 60;

/**
 * Session state for the SPA (Auth LLD §4.2, AU-10).
 *
 * The access token lives only in memory (a ref); the refresh token is an HttpOnly cookie the
 * browser sends to /api/v1/auth/. On load we try a refresh to restore the session. Refreshes are
 * single-flight: concurrent callers share one request, because a second refresh with an already
 * rotated cookie would look like token reuse to the server.
 */
export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState>({ status: 'loading', user: null });
  const accessToken = useRef<string | null>(null);
  const inflight = useRef<Promise<string | null> | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const clearTimer = () => {
    if (timer.current) clearTimeout(timer.current);
    timer.current = null;
  };

  const signedOut = useCallback(() => {
    clearTimer();
    accessToken.current = null;
    setState({ status: 'anonymous', user: null });
  }, []);

  const refreshRef = useRef<() => Promise<string | null>>(() => Promise.resolve(null));

  const accept = useCallback((tokens: TokenResponse) => {
    accessToken.current = tokens.access_token;
    setState({ status: 'authenticated', user: tokens.user });
    clearTimer();
    const delay = Math.max(tokens.expires_in - REFRESH_LEAD_SECONDS, 5) * 1000;
    timer.current = setTimeout(() => void refreshRef.current(), delay);
  }, []);

  const refresh = useCallback((): Promise<string | null> => {
    if (!inflight.current) {
      inflight.current = authApi
        .refresh()
        .then((tokens) => {
          accept(tokens);
          return tokens.access_token;
        })
        .catch((error: unknown) => {
          // Session ended (401/403), or nothing to keep while the service is unreachable.
          if (!(error instanceof ApiError) || error.status === 401 || error.status === 403 || !accessToken.current) {
            signedOut();
          }
          return null;
        })
        .finally(() => {
          inflight.current = null;
        });
    }
    return inflight.current;
  }, [accept, signedOut]);
  refreshRef.current = refresh;

  useEffect(() => {
    configureAuth({ getAccessToken: () => accessToken.current, refresh });
    void refresh();
    return () => {
      configureAuth(null);
      clearTimer();
    };
  }, [refresh]);

  const login = useCallback(
    async (email: string, password: string) => {
      const tokens = await authApi.login({ email, password });
      accept(tokens);
      return tokens.user;
    },
    [accept],
  );

  const logout = useCallback(async () => {
    try {
      await authApi.logout();
    } finally {
      signedOut();
    }
  }, [signedOut]);

  const logoutAll = useCallback(async () => {
    try {
      await authApi.logoutAll();
    } finally {
      signedOut();
    }
  }, [signedOut]);

  const value = useMemo(() => ({ state, login, logout, logoutAll }), [state, login, logout, logoutAll]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside <AuthProvider>');
  return ctx;
}
