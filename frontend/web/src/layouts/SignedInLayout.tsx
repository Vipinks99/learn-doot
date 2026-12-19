import { useState } from 'react';
import { Outlet, useLocation, useNavigate } from 'react-router-dom';
import { AREAS } from '@/app/areas';
import { useAuth } from '@/auth/AuthProvider';
import { displayName, initials } from '@/auth/initials';
import { AppShell, Button, type NavItem } from '@/design-system';

const NAV: NavItem[] = [
  ...AREAS.map((a) => ({ key: a.basePath, label: a.label })),
  { key: '/account/sessions', label: 'Sessions' },
];

/** Shell for every signed-in page. Nav entries are UI groupings, not permissions. */
export function SignedInLayout() {
  const { state, logout } = useAuth();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const [busy, setBusy] = useState(false);
  if (state.status !== 'authenticated') return null;

  const active = NAV.find((item) => pathname === item.key || pathname.startsWith(`${item.key}/`))?.key;
  const area = AREAS.find((a) => a.basePath === active)?.label ?? (active ? 'Account' : undefined);

  const signOut = async () => {
    setBusy(true);
    try {
      await logout();
    } finally {
      navigate('/login', { replace: true, state: { signedOut: true } });
    }
  };

  return (
    <AppShell
      area={area}
      nav={NAV}
      active={active}
      onNavigate={(to) => navigate(to)}
      user={{ name: displayName(state.user), initials: initials(state.user) }}
      action={
        <Button variant="text" size="sm" busy={busy} busyLabel="Signing out…" onClick={signOut}>
          Sign out
        </Button>
      }
    >
      <Outlet />
    </AppShell>
  );
}
