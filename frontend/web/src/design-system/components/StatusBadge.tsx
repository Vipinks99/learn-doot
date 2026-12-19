import { cx } from './cx';

export type Status =
  | 'pending_payment' | 'pending_approval' | 'active' | 'suspended' | 'cancelled' | 'completed'
  | 'scheduled' | 'live' | 'confirmed' | 'failed' | 'refunded' | 'verified' | 'processing' | 'expired';

type Tone = 'pending' | 'active' | 'suspended' | 'cancelled' | 'info' | 'live';

const STATUS: Record<Status, { label: string; tone: Tone }> = {
  pending_payment: { label: 'Awaiting payment', tone: 'pending' },
  pending_approval: { label: 'Awaiting approval', tone: 'pending' },
  active: { label: 'Active', tone: 'active' },
  suspended: { label: 'Suspended', tone: 'suspended' },
  cancelled: { label: 'Cancelled', tone: 'cancelled' },
  completed: { label: 'Completed', tone: 'active' },
  scheduled: { label: 'Scheduled', tone: 'info' },
  live: { label: 'Live', tone: 'live' },
  confirmed: { label: 'Payment confirmed', tone: 'active' },
  failed: { label: 'Payment failed', tone: 'suspended' },
  refunded: { label: 'Refunded', tone: 'cancelled' },
  verified: { label: 'Verified', tone: 'active' },
  processing: { label: 'Processing', tone: 'info' },
  expired: { label: 'Expired', tone: 'cancelled' },
};

export interface StatusBadgeProps {
  status: Status;
  /** Overrides the built-in wording. Keep it the server's state, not a mood. */
  label?: string;
  className?: string;
}

export function StatusBadge({ status, label, className }: StatusBadgeProps) {
  const def = STATUS[status];
  return (
    <span className={cx('ld-badge', `ld-badge--${def.tone}`, className)}>
      <span className={cx('ld-dot', def.tone === 'live' && 'ld-dot--live')} aria-hidden="true" />
      <span className="ld-badge__label">{label ?? def.label}</span>
    </span>
  );
}
