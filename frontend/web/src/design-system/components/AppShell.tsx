import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { RoleChip, type Role } from './RoleChip';
import { Wordmark } from './Wordmark';
import { cx } from './cx';

export interface NavItem {
  key: string;
  label: string;
  /** Live server number; omit rather than render a zero. */
  count?: number;
}

export interface AppShellProps {
  /** The area chip beside the wordmark. A label, not a permission. Omit on the public shell. */
  area?: string;
  nav?: NavItem[];
  active?: string;
  onNavigate?: (key: string) => void;
  /** Top-right action. */
  action?: ReactNode;
  user?: { name: string; initials: string; role?: Role };
  children?: ReactNode;
  className?: string;
}

export function AppShell({ area, nav = [], active, onNavigate, action, user, children, className }: AppShellProps) {
  return (
    <div className={cx('ld-shell', className)}>
      <header className="ld-shell__bar">
        <Link to="/" className="ld-shell__brand" aria-label="Learnदूत home">
          <Wordmark />
        </Link>
        {area ? <span className="ld-chip ld-chip--strong">{area}</span> : null}
        <span className="ld-shell__spacer" />
        {action ?? null}
        {user ? (
          <span className="ld-shell__user">
            <span className="ld-shell__avatar" aria-hidden="true">
              {user.initials}
            </span>
            <span className="ld-shell__who">
              <span className="ld-shell__name">{user.name}</span>
              {user.role ? <RoleChip role={user.role} /> : null}
            </span>
          </span>
        ) : null}
      </header>
      <div className={cx('ld-shell__body', !nav.length && 'ld-shell__body--full')}>
        {nav.length ? (
          <nav className="ld-shell__nav" aria-label="Sections">
            {nav.map((item) => {
              const on = item.key === active;
              return (
                <button
                  key={item.key}
                  type="button"
                  className={cx('ld-shell__navbtn', on && 'is-on')}
                  aria-current={on ? 'page' : undefined}
                  onClick={() => onNavigate?.(item.key)}
                >
                  <span>{item.label}</span>
                  {item.count != null ? <span className="ld-shell__count">{item.count}</span> : null}
                </button>
              );
            })}
          </nav>
        ) : null}
        <main className="ld-shell__main">{children}</main>
      </div>
    </div>
  );
}
