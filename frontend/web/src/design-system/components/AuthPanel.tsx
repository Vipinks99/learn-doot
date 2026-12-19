import { useId, type ReactNode } from 'react';
import { AlertIcon, InboxIcon } from './icons';
import { cx } from './cx';

export interface AuthPanelProps {
  title: string;
  description?: string;
  /** The step's state, announced as a live region. */
  notice?: ReactNode;
  noticeTone?: 'info' | 'error';
  footer?: ReactNode;
  children?: ReactNode;
  className?: string;
}

/** The bordered 420px frame every identity step sits in. Its title is the page's h1. */
export function AuthPanel({ title, description, notice, noticeTone = 'info', footer, children, className }: AuthPanelProps) {
  const titleId = useId();
  return (
    <section className={cx('ld-panel', className)} aria-labelledby={titleId}>
      <h1 className="ld-panel__title" id={titleId}>
        {title}
      </h1>
      {description ? <p className="ld-panel__desc">{description}</p> : null}
      {notice ? (
        <div className={cx('ld-notice', `ld-notice--${noticeTone}`)} role={noticeTone === 'error' ? 'alert' : 'status'}>
          <span className="ld-notice__icon">{noticeTone === 'error' ? <AlertIcon size={18} /> : <InboxIcon size={18} />}</span>
          <span>{notice}</span>
        </div>
      ) : null}
      <div className="ld-panel__body">{children}</div>
      {footer ? <p className="ld-panel__footer">{footer}</p> : null}
    </section>
  );
}
