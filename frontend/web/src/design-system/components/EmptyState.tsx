import type { ReactNode } from 'react';
import { AlertIcon, ClockIcon, LockIcon, SearchIcon } from './icons';
import { cx } from './cx';

export interface EmptyStateProps {
  /** empty = no results. locked = no entitlement. error = a service failed. unavailable = throttled or outside a window. */
  kind?: 'empty' | 'locked' | 'error' | 'unavailable';
  title: string;
  description?: ReactNode;
  /** A Button or ButtonLink; the consumer owns the action. */
  action?: ReactNode;
  /** X-Request-ID, shown so support can find the log line. */
  correlationId?: string | null;
  className?: string;
}

const ICONS = { empty: SearchIcon, locked: LockIcon, error: AlertIcon, unavailable: ClockIcon };

export function EmptyState({ kind = 'empty', title, description, action, correlationId, className }: EmptyStateProps) {
  const Icon = ICONS[kind];
  return (
    <div className={cx('ld-empty', `ld-empty--${kind}`, className)} role={kind === 'error' ? 'alert' : 'status'}>
      <span className="ld-empty__icon">
        <Icon size={28} />
      </span>
      <h3 className="ld-empty__title">{title}</h3>
      {description ? <p className="ld-empty__desc">{description}</p> : null}
      {action ?? null}
      {correlationId ? <p className="ld-empty__id">Reference {correlationId}</p> : null}
    </div>
  );
}
