import { cx } from './cx';

export type Role = 'owner' | 'admin' | 'teacher' | 'accountant' | 'staff' | 'student' | 'platform_admin';

const ROLES: Record<Role, string> = {
  owner: 'Owner',
  admin: 'Admin',
  teacher: 'Teacher',
  accountant: 'Accountant',
  staff: 'Staff',
  student: 'Student',
  platform_admin: 'Platform admin',
};

export function RoleChip({ role, className }: { role: Role; className?: string }) {
  const strong = role === 'owner' || role === 'platform_admin';
  return <span className={cx('ld-chip', strong && 'ld-chip--strong', className)}>{ROLES[role]}</span>;
}
