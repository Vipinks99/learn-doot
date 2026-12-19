import type { Area } from '@/app/areas';
import { EmptyState, SectionHeader } from '@/design-system';

export function AreaHome({ area }: { area: Area }) {
  return (
    <>
      <SectionHeader level={1} title={area.label} description={area.description} />
      <EmptyState
        title="Nothing here yet"
        description="This area fills in as its services come online. What you can see here is decided by each service, not by this menu."
      />
    </>
  );
}
