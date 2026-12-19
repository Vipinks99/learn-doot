import { useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { ApiError } from '@/api/client';
import { authApi } from '@/auth/api';
import { fieldErrors } from '@/auth/messages';
import { AuthPanel, Button, ButtonLink, TextField } from '@/design-system';

export function RegisterPage() {
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [failure, setFailure] = useState<string | null>(null);
  const [sentTo, setSentTo] = useState<string | null>(null);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setErrors({});
    setFailure(null);
    try {
      await authApi.register({ email, password, full_name: fullName });
      setSentTo(email);
    } catch (error) {
      const fields = fieldErrors(error);
      setErrors(fields);
      if (!Object.keys(fields).length) {
        const ref = error instanceof ApiError && error.requestId ? ` Reference ${error.requestId}.` : '';
        setFailure(`We could not create your account right now. Try again shortly.${ref}`);
      }
    } finally {
      setBusy(false);
    }
  };

  if (sentTo) {
    // Same confirmation whether or not the address already has an account (Auth LLD §7.3).
    return (
      <div className="app-auth">
        <AuthPanel
          title="Check your email"
          notice={`If ${sentTo} can be registered, we have sent a verification link to it. The link works once and expires in 24 hours.`}
          footer="You can sign in after verifying your email."
        >
          <ButtonLink to="/login" variant="outline" block>
            Go to sign in
          </ButtonLink>
        </AuthPanel>
      </div>
    );
  }

  return (
    <div className="app-auth">
      <AuthPanel
        title="Create your account"
        description="One account works for every institute, as a student, teacher or owner."
        notice={failure ?? undefined}
        noticeTone="error"
        footer={
          <span>
            Already have an account? <Link to="/login">Sign in</Link>
          </span>
        }
      >
        <form onSubmit={submit} noValidate style={{ display: 'contents' }}>
          <TextField
            label="Full name"
            name="full_name"
            autoComplete="name"
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            error={Boolean(errors.full_name)}
            helperText={errors.full_name}
          />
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
            autoComplete="new-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            error={Boolean(errors.password)}
            helperText={errors.password ?? 'At least 10 characters. A passphrase works well.'}
          />
          <Button type="submit" block busy={busy} busyLabel="Creating account…">
            Create account
          </Button>
        </form>
      </AuthPanel>
    </div>
  );
}
