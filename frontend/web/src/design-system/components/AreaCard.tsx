import { ButtonLink } from './Button';
import { cx } from './cx';

export interface AreaCardProps {
  label: string;
  description: string;
  /** Where the card's action navigates. */
  to: string;
  actionLabel?: string;
  className?: string;
}

export function AreaCard({ label, description, to, actionLabel = 'Open', className }: AreaCardProps) {
  return (
    <article className={cx('ld-card', 'ld-area', className)}>
      <h3 className="ld-area__label">{label}</h3>
      <p className="ld-area__desc">{description}</p>
      <div className="ld-area__foot">
        <ButtonLink to={to} variant="text" size="sm" aria-label={`${actionLabel} ${label}`}>
          {actionLabel}
        </ButtonLink>
      </div>
    </article>
  );
}
