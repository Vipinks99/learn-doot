import type { ReactNode } from 'react';
import { cx } from './cx';

export interface SectionHeaderProps {
  title: string;
  description?: string;
  action?: ReactNode;
  /** Heading level; the page's first header is its h1. */
  level?: 1 | 2;
  className?: string;
}

export function SectionHeader({ title, description, action, level = 2, className }: SectionHeaderProps) {
  const Heading = level === 1 ? 'h1' : 'h2';
  return (
    <div className={cx('ld-sechead', className)}>
      <div className="ld-sechead__text">
        <Heading className="ld-sechead__title">{title}</Heading>
        {description ? <p className="ld-sechead__desc">{description}</p> : null}
      </div>
      {action ? <div className="ld-sechead__action">{action}</div> : null}
    </div>
  );
}
