import type { MouseEvent, ReactNode } from 'react';
import { Link, type LinkProps } from 'react-router-dom';
import { cx } from './cx';

type Variant = 'fill' | 'outline' | 'text';

interface Common {
  /** fill = one primary action per view. outline = secondary. text = tertiary, inline. */
  variant?: Variant;
  size?: 'md' | 'sm';
  block?: boolean;
  icon?: ReactNode;
  children?: ReactNode;
  className?: string;
}

export interface ButtonProps extends Common {
  /** Disables and sets aria-busy. Hold it for the whole request so a second press cannot repeat it. */
  busy?: boolean;
  busyLabel?: string;
  disabled?: boolean;
  type?: 'button' | 'submit' | 'reset';
  onClick?: (e: MouseEvent<HTMLButtonElement>) => void;
}

const classes = ({ variant = 'fill', size, block, className }: Common) =>
  cx('ld-btn', `ld-btn--${variant}`, size === 'sm' && 'ld-btn--sm', block && 'ld-btn--block', className);

export function Button({ busy, busyLabel, disabled, type = 'button', onClick, icon, children, ...rest }: ButtonProps) {
  return (
    <button
      type={type}
      className={classes(rest)}
      disabled={Boolean(disabled || busy)}
      aria-busy={busy ? 'true' : undefined}
      onClick={onClick}
    >
      {icon ? <span className="ld-btn__icon">{icon}</span> : null}
      <span>{busy && busyLabel ? busyLabel : children}</span>
    </button>
  );
}

/** A navigating action styled as a Button (design system: "swapped for a link styled with the same classes"). */
export function ButtonLink({ to, icon, children, variant, size, block, className, ...linkProps }: Common & LinkProps) {
  return (
    <Link to={to} className={classes({ variant, size, block, className })} {...linkProps}>
      {icon ? <span className="ld-btn__icon">{icon}</span> : null}
      <span>{children}</span>
    </Link>
  );
}
