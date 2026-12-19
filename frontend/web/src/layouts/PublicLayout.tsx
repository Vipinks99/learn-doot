import { Outlet } from 'react-router-dom';
import { useAuth } from '@/auth/AuthProvider';
import { AppShell, ButtonLink } from '@/design-system';

export function PublicLayout() {
  const { state } = useAuth();
  const action =
    state.status === 'authenticated' ? (
      <ButtonLink to="/student" variant="outline" size="sm">
        Open dashboard
      </ButtonLink>
    ) : (
      <ButtonLink to="/login" size="sm">
        Sign in
      </ButtonLink>
    );
  return (
    <AppShell action={state.status === 'loading' ? undefined : action}>
      <Outlet />
    </AppShell>
  );
}
