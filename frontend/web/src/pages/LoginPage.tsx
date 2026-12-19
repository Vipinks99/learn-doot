import { useState, type FormEvent } from 'react';
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import { ApiError } from '@/api/client';
import { authApi } from '@/auth/api';
import { useAuth } from '@/auth/AuthProvider';
import { fieldErrors, retryAfterText } from '@/auth/messages';
import { safeNext } from '@/auth/RequireAuth';
import { AuthPanel, Button, TextField } from '@/design-system';

type Notice = { tone: 'info' | 'error'; text: string } | null;

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [params] = useSearchParams();
  const signedOut = Boolean((location.state as { signedOut?: boolean } | null)?.signedOut);

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [notice, setNotice] = useState<Notice>(signedOut ? { tone: 'info', text: 'You have signed out.' } : null);
  const [unverified, setUnverified] = useState(false);
  const [resent, setResent] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setErrors({});
    setNotice(null);
    setUnverified(false);
    try {
      await login(email, password);
      navigate(safeNext(params.get('next')), { replace: true });
    } catch (error) {
      setErrors(fieldErrors(error));
      setNotice(noticeFor(error));
      setUnverified(error instanceof ApiError && error.code === 'email_not_verified');
    } finally {
      setBusy(false);
    }
  };

  const resend = async () => {
    try {
      await authApi.resendVerification(email);
    } finally {
      setResent(true); // same confirmation either way (enumeration resistance)
    }
  };

  return (
    <div className="app-auth">
      <AuthPanel
        title="Sign in"
        description="Use the email and password for your Learnदूत account."
        notice={resent ? 'If that address needs verifying, a new link is on its way.' : notice?.text}
        noticeTone={resent ? 'info' : notice?.tone}
        footer={
          <span className="app-auth__links">
            <span>
              New here? <Link to="/register">Create an account</Link>
            </span>
          </span>
        }
      >
        <form onSubmit={submit} noValidate style={{ display: 'contents' }}>
          <TextField
            label="Email"
            name="email"
            type="email"
            autoComplete="email"
            inputMode="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            error={Boolean(errors.email)}
            helperText={errors.email}
          />
          <TextField
            label="Password"
            name="password"
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            error={Boolean(errors.password)}
            helperText={errors.password}
          />
          <Button type="submit" block busy={busy} busyLabel="Signing in…">
            Sign in
          </Button>
          {unverified && !resent ? (
            <Button variant="outline" block onClick={resend}>
              Send a new verification link
            </Button>
          ) : null}
        </form>
      </AuthPanel>
    </div>
  );
}

function noticeFor(error: unknown): Notice {
  if (!(error instanceof ApiError)) return { tone: 'error', text: 'Something unexpected happened. Try again.' };
  switch (error.code) {
    case 'validation_error':
      return null;
    case 'invalid_credentials':
      return { tone: 'error', text: 'Email or password is incorrect.' };
    case 'email_not_verified':
      return { tone: 'info', text: 'Verify your email address first. Check your inbox for the link we sent.' };
    case 'account_locked': {
      const seconds = Number(error.details.retry_after_seconds ?? 0);
      return { tone: 'error', text: `Too many failed attempts. Try again in ${retryAfterText(seconds)}.` };
    }
    case 'account_inactive':
      return { tone: 'error', text: 'This account is not active. Contact support if you think this is a mistake.' };
    default:
      return {
        tone: 'error',
        text: `Sign-in is unavailable right now. Try again shortly.${error.requestId ? ` Reference ${error.requestId}.` : ''}`,
      };
  }
}
