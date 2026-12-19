import type { ReactNode } from 'react';

function Svg({ size = 20, children }: { size?: number; children: ReactNode }) {
  return (
    <svg
      className="ld-icon"
      viewBox="0 0 24 24"
      width={size}
      height={size}
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      {children}
    </svg>
  );
}

type Icon = (props: { size?: number }) => JSX.Element;

export const LockIcon: Icon = ({ size }) => (
  <Svg size={size}>
    <rect x={4.5} y={10.5} width={15} height={10} rx={2} />
    <path d="M8 10.5V7.5a4 4 0 0 1 8 0v3" />
  </Svg>
);
export const AlertIcon: Icon = ({ size }) => (
  <Svg size={size}>
    <path d="M12 4.5 21 20H3z" />
    <path d="M12 10v4" />
    <circle cx={12} cy={17} r={0.9} fill="currentColor" stroke="none" />
  </Svg>
);
export const ClockIcon: Icon = ({ size }) => (
  <Svg size={size}>
    <circle cx={12} cy={12} r={8} />
    <path d="M12 7.5V12l3 2" />
  </Svg>
);
export const SearchIcon: Icon = ({ size }) => (
  <Svg size={size}>
    <circle cx={11} cy={11} r={6.5} />
    <path d="m16 16 4 4" />
  </Svg>
);
export const InboxIcon: Icon = ({ size }) => (
  <Svg size={size}>
    <path d="M4 13h4l1.5 3h5L16 13h4" />
    <path d="M4 13 6.5 5h11L20 13v5a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2z" />
  </Svg>
);
export const CheckIcon: Icon = ({ size }) => (
  <Svg size={size}>
    <path d="m4.5 12.5 5 5 10-11" />
  </Svg>
);
