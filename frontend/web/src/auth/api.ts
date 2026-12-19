import { apiRequest } from '@/api/client';

export interface AuthUser {
  id: string;
  email: string;
  full_name: string;
  email_verified: boolean;
}

export interface TokenResponse {
  access_token: string;
  token_type: 'Bearer';
  expires_in: number;
  user: AuthUser;
}

export interface SessionInfo {
  id: string;
  auth_method: 'password' | 'google';
  created_at: string;
  last_used_at: string;
  expires_at: string;
  ip_network: string | null;
  user_agent: string;
  current: boolean;
}

const AUTH = '/auth';

export const authApi = {
  register: (body: { email: string; password: string; full_name?: string }) =>
    apiRequest<{ detail: string }>(`${AUTH}/register/`, { method: 'POST', body }),
  verifyEmail: (token: string) =>
    apiRequest<{ status: 'verified' | 'already_verified' }>(`${AUTH}/verify-email/`, { method: 'POST', body: { token } }),
  resendVerification: (email: string) =>
    apiRequest<{ detail: string }>(`${AUTH}/verify-email/resend/`, { method: 'POST', body: { email } }),
  login: (body: { email: string; password: string }) =>
    apiRequest<TokenResponse>(`${AUTH}/login/`, { method: 'POST', body }),
  refresh: () => apiRequest<TokenResponse>(`${AUTH}/token/refresh/`, { method: 'POST' }),
  logout: () => apiRequest<void>(`${AUTH}/logout/`, { method: 'POST' }),
  logoutAll: () => apiRequest<void>(`${AUTH}/logout-all/`, { method: 'POST', auth: true }),
  sessions: () => apiRequest<{ results: SessionInfo[] }>(`${AUTH}/sessions/`, { auth: true }),
  revokeSession: (id: string) => apiRequest<void>(`${AUTH}/sessions/${id}/`, { method: 'DELETE', auth: true }),
};
