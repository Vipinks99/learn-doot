import { AREAS } from '@/app/areas';
import { AreaCard } from '@/design-system';

export function HomePage() {
  return (
    <>
      <div className="app-hero">
        <h1 className="app-hero__title">Discover coaching institutes and educators</h1>
        <p className="app-hero__desc">
          Learn online, offline or both. Find a program near you or anywhere in the world.
        </p>
      </div>
      <div className="app-grid">
        {AREAS.map((area) => (
          <AreaCard key={area.key} label={area.label} description={area.description} to={area.basePath} />
        ))}
      </div>
    </>
  );
}
