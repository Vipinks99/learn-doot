import { AppShell, ButtonLink, EmptyState } from '@/design-system';

export function NotFoundPage() {
  return (
    <AppShell>
      <EmptyState
        title="Page not found"
        description="The address may be mistyped, or the page has moved."
        action={
          <ButtonLink to="/" size="sm">
            Go home
          </ButtonLink>
        }
      />
    </AppShell>
  );
}
