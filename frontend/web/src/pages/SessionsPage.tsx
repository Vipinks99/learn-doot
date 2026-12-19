import { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ApiError } from '@/api/client';
import { authApi, type SessionInfo } from '@/auth/api';
import { useAuth } from '@/auth/AuthProvider';
import { Button, DataTable, EmptyState, SectionHeader, StatusBadge } from '@/design-system';

const when = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' });

function device(agent: string): string {
  if (!agent) return 'Unknown device';
  const browser = /Edg\//.test(agent) ? 'Edge' : /Chrome\//.test(agent) ? 'Chrome' : /Firefox\//.test(agent) ? 'Firefox' : /Safari\//.test(agent) ? 'Safari' : 'Browser';
  const os = /Android/.test(agent) ? 'Android' : /iPhone|iPad/.test(agent) ? 'iOS' : /Windows/.test(agent) ? 'Windows' : /Mac OS X/.test(agent) ? 'macOS' : /Linux/.test(agent) ? 'Linux' : '';
  return os ? `${browser} on ${os}` : browser;
}

type Load = { phase: 'loading' } | { phase: 'ready'; sessions: SessionInfo[] } | { phase: 'error'; requestId: string | null };

export function SessionsPage() {
  const { logoutAll } = useAuth();
  const navigate = useNavigate();
  const [load, setLoad] = useState<Load>({ phase: 'loading' });
  const [revoking, setRevoking] = useState<string | null>(null);
  const [signingOutAll, setSigningOutAll] = useState(false);

  const fetchSessions = useCallback(async () => {
    try {
      const { results } = await authApi.sessions();
      setLoad({ phase: 'ready', sessions: results });
    } catch (error) {
      setLoad({ phase: 'error', requestId: error instanceof ApiError ? error.requestId : null });
    }
  }, []);

  useEffect(() => {
    void fetchSessions();
  }, [fetchSessions]);

  const revoke = async (id: string) => {
    setRevoking(id);
    try {
      await authApi.revokeSession(id);
    } finally {
      setRevoking(null);
      await fetchSessions();
    }
  };

  const signOutEverywhere = async () => {
    setSigningOutAll(true);
    try {
      await logoutAll();
    } finally {
      navigate('/login', { replace: true, state: { signedOut: true } });
    }
  };

  return (
    <>
      <SectionHeader
        level={1}
        title="Sessions"
        description="Devices signed in to your account. Signing a device out takes effect within 10 minutes."
        action={
          <Button variant="outline" busy={signingOutAll} busyLabel="Signing out…" onClick={signOutEverywhere}>
            Sign out everywhere
          </Button>
        }
      />
      {load.phase === 'loading' ? <div className="app-loading" role="status" aria-label="Loading sessions" /> : null}
      {load.phase === 'error' ? (
        <EmptyState
          kind="error"
          title="Sessions could not be loaded"
          description="The account service did not respond. Your sessions are unaffected."
          correlationId={load.requestId}
          action={
            <Button size="sm" onClick={() => void fetchSessions()}>
              Try again
            </Button>
          }
        />
      ) : null}
      {load.phase === 'ready' ? (
        <DataTable
          caption="Active sessions"
          columns={[
            { key: 'device', label: 'Device' },
            { key: 'method', label: 'Signed in with' },
            { key: 'network', label: 'Network' },
            { key: 'lastUsed', label: 'Last active' },
            { key: 'action', label: 'Action', align: 'right' },
          ]}
          rows={load.sessions.map((s) => ({
            key: s.id,
            cells: {
              device: (
                <span className="app-actions">
                  {device(s.user_agent)}
                  {s.current ? <StatusBadge status="active" label="This device" /> : null}
                </span>
              ),
              method: s.auth_method === 'google' ? 'Google' : 'Password',
              network: s.ip_network ?? '—',
              lastUsed: when.format(new Date(s.last_used_at)),
              action: s.current ? (
                <span className="app-muted">Current</span>
              ) : (
                <Button
                  variant="text"
                  size="sm"
                  busy={revoking === s.id}
                  busyLabel="Signing out…"
                  onClick={() => void revoke(s.id)}
                >
                  Sign out
                </Button>
              ),
            },
          }))}
          emptyText="No active sessions."
        />
      ) : null}
    </>
  );
}
