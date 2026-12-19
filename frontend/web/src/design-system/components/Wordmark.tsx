import { cx } from './cx';

export interface WordmarkProps {
  /** 'lg' renders at h4 (34px) for a marketing header; default is h6 (20px) for the app bar. */
  size?: 'md' | 'lg';
  className?: string;
}

/** Text mark: placeholder until the approved SVG logo master exists. */
export function Wordmark({ size = 'md', className }: WordmarkProps) {
  return (
    <span className={cx('ld-wordmark', size === 'lg' && 'ld-wordmark--lg', className)} role="img" aria-label="Learnदूत">
      <span className="ld-wordmark__latin" aria-hidden="true">
        Learn
      </span>
      <span className="ld-wordmark__deva" lang="hi" aria-hidden="true">
        दूत
      </span>
    </span>
  );
}
