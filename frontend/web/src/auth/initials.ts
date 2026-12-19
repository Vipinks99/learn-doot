import type { AuthUser } from './api';

export function displayName(user: AuthUser): string {
  return user.full_name.trim() || user.email;
}

export function initials(user: AuthUser): string {
  const source = user.full_name.trim() || user.email.split('@')[0] || '?';
  const parts = source.split(/\s+/).filter(Boolean);
  const letters = parts.length > 1 ? parts[0]![0]! + parts[parts.length - 1]![0]! : source.slice(0, 2);
  return letters.toUpperCase();
}
