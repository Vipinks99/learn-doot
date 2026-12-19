import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import { errorBody, mockFetch } from '@/test/fetchMock';
import { VerifyEmailPage } from './VerifyEmailPage';

afterEach(() => {
  cleanup();
  window.history.replaceState(null, '', '/');
});

function renderAt(hash: string) {
  window.history.replaceState(null, '', `/verify-email${hash}`);
  return render(
    <MemoryRouter>
      <VerifyEmailPage />
    </MemoryRouter>,
  );
}

describe('VerifyEmailPage', () => {
  it('posts the fragment token once and removes it from the address bar', async () => {
    const calls = mockFetch(() => ({ status: 200, body: { status: 'verified' } }));
    renderAt('#token=abc123');
    expect(await screen.findByText('Email verified')).toBeTruthy();
    expect(calls).toHaveLength(1);
    expect(JSON.parse(String(calls[0]!.init.body))).toEqual({ token: 'abc123' });
    expect(window.location.hash).toBe('');
  });

  it('offers a new link when the token expired', async () => {
    mockFetch(() => ({ status: 400, body: errorBody('token_expired') }));
    renderAt('#token=old');
    expect(await screen.findByText(/has expired/)).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Send a new link' })).toBeTruthy();
  });

  it('handles a link without a token', async () => {
    const calls = mockFetch(() => ({ status: 500 }));
    renderAt('');
    expect(await screen.findByText(/link is incomplete/)).toBeTruthy();
    expect(calls).toHaveLength(0);
  });
});
