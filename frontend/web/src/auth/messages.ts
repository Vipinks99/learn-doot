import { ApiError } from '@/api/client';

export function retryAfterText(seconds: number): string {
  if (seconds < 90) return `${Math.max(seconds, 1)} seconds`;
  const minutes = Math.ceil(seconds / 60);
  if (minutes < 90) return `${minutes} minutes`;
  return `${Math.ceil(minutes / 60)} hours`;
}

/** Field errors from a validation_error body, flattened to one message per field. */
export function fieldErrors(error: unknown): Record<string, string> {
  if (!(error instanceof ApiError) || error.code !== 'validation_error') return {};
  const out: Record<string, string> = {};
  for (const [field, value] of Object.entries(error.details)) {
    out[field] = Array.isArray(value) ? String(value[0]) : String(value);
  }
  return out;
}

export function requestIdOf(error: unknown): string | null {
  return error instanceof ApiError ? error.requestId : null;
}
