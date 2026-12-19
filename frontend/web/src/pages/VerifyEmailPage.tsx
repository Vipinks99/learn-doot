import { useEffect, useRef, useState, type FormEvent } from 'react';
import { ApiError } from '@/api/client';
import { authApi } from '@/auth/api';
import { AuthPanel, Button, ButtonLink, TextField } from '@/design-system';

type Phase = 'verifying' | 'verified' | 'already_verified' | 'expired' | 'invalid' | 'missing' | 'unavailable';

/** Reads the single-use token from the URL fragment (#token=…), which never reaches a server log. */
function takeTokenFromFragment(): string | null {
  const token = new URLSearchParams(window.location.hash.slice(1)).get('token');
  if (token) window.history.replaceState(null, '', window.location.pathname + window.location.search);
  return token;
}

export function VerifyEmailPage() {
  const [phase, setPhase] = useState<Phase>('verifying');
  const started = useRef(false);

  useEffect(() => {
    if (started.current) return; // StrictMode double-invoke: the token is single-use
    started.current = true;
    const token = takeTokenFromFragment();
    if (!token) {
      setPhase('missing');
      return;
    }
    authApi
      .verifyEmail(token)
      .then((result) => setPhase(result.status))
      .catch((error: unknown) => {
        if (error instanceof ApiError && error.code === 'token_expired') setPhase('expired');
        else if (error instanceof ApiError && error.code === 'token_invalid') setPhase('invalid');
        else setPhase('unavailable');
      });
  }, []);

  if (phase === 'verifying') {
    return (
      <div className="app-auth">
        <AuthPanel title="Verifying your email" notice="Checking your link…" />
      </div>
    );
  }
  if (phase === 'verified' || phase === 'already_verified') {
    return (
      <div className="app-auth">
        <AuthPanel
          title={phase === 'verified' ? 'Email verified' : 'Email already verified'}
          notice="Your email address is confirmed. You can sign in now."
        >
          <ButtonLink to="/login" block>
            Sign in
          </ButtonLink>
        </AuthPanel>
      </div>
    );
  }
  const copy: Record<Exclude<Phase, 'verifying' | 'verified' | 'already_verified'>, string> = {
    expired: 'This verification link has expired. Request a new one below.',
    invalid: 'This verification link is not valid. It may have been replaced by a newer one.',
    missing: 'The verification link is incomplete. Open the link from your email again, or request a new one.',
    unavailable: 'We could not check your link right now. Try opening it again shortly.',
  };
  return (
    <div className="app-auth">
      <AuthPanel title="Verify your email" notice={copy[phase]} noticeTone={phase === 'unavailable' ? 'error' : 'info'}>
        <ResendForm />
      </AuthPanel>
    </div>
  );
}

function ResendForm() {
  const [email, setEmail] = useState('');
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    try {
      await authApi.resendVerification(email);
    } catch {
      // Same confirmation whatever happened: never reveal whether the address exists.
    } finally {
      setBusy(false);
      setSent(true);
    }
  };

  if (sent) {
    return <p className="app-muted">If that address needs verifying, a new link is on its way.</p>;
  }
  return (
    <form onSubmit={submit} style={{ display: 'contents' }}>
      <TextField
        label="Email"
        name="email"
        type="email"
        autoComplete="email"
        inputMode="email"
        required
        value={email}
        onChange={(e) => setEmail(e.target.value)}
      />
      <Button type="submit" variant="outline" block busy={busy} busyLabel="Sending…">
        Send a new link
      </Button>
    </form>
  );
}
