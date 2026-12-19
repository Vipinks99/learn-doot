# Learnदूत — Auth Service LLD

**Status:** Decisions AU-1–AU-15 accepted 2026-12-18; ready for implementation\
**Date:** 2026-12-18\
**Owner service:** `auth-service`\
**Parent:** [`service-level-lld.md`](service-level-lld.md) §3.2\
**Baseline:** HLD §3.2, §4, §11; LLD Roadmap §4.2, §8

Items marked **[Decision AU-n]** refer to the accepted decisions in §14 (recorded in [`accepted-decisions.md`](../decisions/accepted-decisions.md)). Physical DDL goes in `docs/database-design/auth-db.md`, the OpenAPI spec in `docs/api-contracts/openapi/auth.yaml`, and event schemas in `docs/event-contracts/schemas/auth.*`. This document is the source for all three.

---

## 1. Purpose and boundaries

**Owns**
- One global identity per person (`User`).
- Email/password credentials, Google OAuth identities and their linking.
- Access-token issuance and refresh-session lifecycle (rotation, revocation, logout).
- Email verification and password reset.
- Authentication security events, throttling and lockout.
- Public signing keys (JWKS) and service-client credentials ([Decision AU-9]).

**Does not own**
- Organization membership or roles (Organization Service). Tokens carry **no** organization roles.
- Student registration or enrollment (Admission Service).
- User-facing profile data beyond identity basics (name, email, avatar URL).
- Email delivery (Notification Service sends; Auth only emits events).

**Principle:** Auth answers *who is calling*, never *what may they do in organization X*.

---

## 2. Internal apps

| App | Responsibility | Main models |
|---|---|---|
| `accounts` | Identity, account status, profile basics | `User` |
| `credentials` | Password hashing, password change, password policy | (fields on `User`), `PasswordHistory` [AU-6] |
| `oauth` | Google sign-in, OAuth state/PKCE, identity linking | `OAuthIdentity`, `OAuthLoginState` |
| `auth_sessions` | Refresh sessions, rotation, reuse detection, revocation | `RefreshSession` |
| `verification` | Email verification and password reset tokens | `EmailVerificationToken`, `PasswordResetToken` |
| `security` | Security events, throttling, lockout, signing keys, service clients | `SecurityEvent`, `SigningKey`, `ServiceClient` |
| `common` (scaffolded) | Correlation ID, logging, health, DB router | — |
| `outbox` (new, shared pattern) | Transactional outbox for domain events | `OutboxEvent` |

Layering per service: `views.py` → `services.py` (use cases, transactions) → domain rules → ORM and adapters (`adapters/google.py`, `adapters/keys.py`).

---

## 3. Data model (logical)

All primary keys are UUIDs. Instants are `timestamptz` in UTC. Secrets are stored **only as hashes**.

### 3.1 `User` (`accounts`)

| Field | Type | Null | Notes |
|---|---|---|---|
| `id` | UUID | no | PK, `uuid4` |
| `email` | varchar(254) | no | Stored as normalized (domain lowercased); unique case-insensitive (`Lower(email)`) |
| `password` | varchar(128) | no | Django hasher string; unusable for OAuth-only users |
| `full_name` | varchar(150) | no | Default `''` [AU-1] |
| `avatar_url` | varchar(500) | yes | Typically from Google |
| `status` | varchar(20) | no | `active` \| `suspended` \| `deactivated`, default `active` [AU-1] |
| `email_verified_at` | timestamptz | yes | Null means unverified |
| `password_changed_at` | timestamptz | yes | Used to invalidate older reset tokens and sessions |
| `last_login` | timestamptz | yes | From `AbstractBaseUser` |
| `failed_login_count` | int | no | Default 0; reset on success |
| `locked_until` | timestamptz | yes | Temporary lockout |
| `token_version` | int | no | Default 0; bump revokes all access tokens on next check [AU-4] |
| `is_platform_admin` | bool | no | Default false; platform staff only, not an organization role [AU-2] |
| `created_at` / `updated_at` | timestamptz | no | |

**Constraints:** `UNIQUE (lower(email))`; `CHECK (status IN (...))`; `CHECK (failed_login_count >= 0)`.\
**Change from scaffold:** the scaffold has `is_active`. Proposal: replace it with `status`, plus an `is_active` property (`status == 'active'`) for Django compatibility. This is a new migration `0002`, safe because no environment has data yet.

State machine:

```text
          suspend (platform admin)            deactivate (user or admin)
 active ───────────────────────────► suspended ─────────────────► deactivated
   ▲  ◄──────────── reinstate ──────────┘                              │
   └──────────────────────────── reactivate [AU-3] ───────────────────┘
```

On `suspended` and `deactivated`, all refresh sessions are revoked, `token_version` is bumped, and `auth.user_deactivated` or `auth.user_suspended` is emitted.

### 3.2 `OAuthIdentity` (`oauth`)

| Field | Type | Notes |
|---|---|---|
| `id` | UUID | PK |
| `user_id` | FK → User | `on_delete=CASCADE` |
| `provider` | varchar(30) | `google` (extensible) |
| `provider_subject` | varchar(255) | Google `sub`; never key on email |
| `email_at_link` | varchar(254) | Snapshot for audit |
| `email_verified_by_provider` | bool | Google `email_verified` at link time |
| `linked_at`, `last_used_at` | timestamptz | |

**Constraints:** `UNIQUE (provider, provider_subject)`; `UNIQUE (user_id, provider)`, so one Google account per user [AU-5].

### 3.3 `OAuthLoginState` (`oauth`)

Short-lived server-side record for the authorization-code + PKCE flow.

| Field | Notes |
|---|---|
| `id` | UUID |
| `state_hash` | SHA-256 of the `state` sent to Google; unique |
| `code_verifier` | Encrypted at rest (Fernet; key from env) |
| `nonce_hash` | For ID-token `nonce` check |
| `redirect_after` | Allow-listed relative path only |
| `intent` | `login` \| `link` (link requires an authenticated user) |
| `user_id` | Set only for `link` |
| `expires_at` | `created_at + 10 min`; single use (`consumed_at`) |

This table could live in Redis, but PostgreSQL keeps it auditable and durable. Expired rows are purged by a Celery beat job.

### 3.4 `RefreshSession` (`auth_sessions`)

One row per issued refresh token. Rotation creates a new row in the same **family**.

| Field | Type | Notes |
|---|---|---|
| `id` | UUID | PK; also the refresh token's `jti` |
| `user_id` | FK → User | |
| `family_id` | UUID | Constant across rotations; indexed |
| `parent_id` | FK → self | Null for the first token in a family |
| `token_hash` | char(64) | SHA-256 of the opaque token; unique |
| `status` | varchar(20) | `active` \| `rotated` \| `revoked` \| `expired` |
| `issued_at` | timestamptz | |
| `expires_at` | timestamptz | Sliding: `min(issued_at + idle_ttl, family_started_at + absolute_ttl)` |
| `family_started_at` | timestamptz | For absolute lifetime |
| `rotated_at`, `revoked_at` | timestamptz | |
| `revoke_reason` | varchar(30) | `logout`, `logout_all`, `reuse_detected`, `password_changed`, `password_reset`, `account_suspended`, `admin` |
| `auth_method` | varchar(20) | `password` \| `google` |
| `ip_address` | inet | Truncated or anonymized per retention policy [AU-12] |
| `user_agent` | varchar(300) | |

**Indexes:** `(user_id, status)`, `(family_id)`, `(expires_at) WHERE status = 'active'`.\
**Constraint:** `CHECK (expires_at > issued_at)`.

The refresh token value is opaque: 32 random bytes, base64url. It is **not** a JWT, so it can be revoked server-side and never parsed by clients.

### 3.5 `EmailVerificationToken` / `PasswordResetToken` (`verification`)

| Field | Notes |
|---|---|
| `id` | UUID |
| `user_id` | FK |
| `token_hash` | SHA-256 of the 32-byte random token; unique |
| `email` | Email the token was issued for (verification only); must still equal the user's email when consumed |
| `expires_at` | Verification 24 h, reset 30 min [AU-7] |
| `consumed_at` | Single use |
| `created_at`, `requested_ip` | |

Issuing a new token deletes earlier unconsumed tokens of the same kind for that user. Verification links put the token in the URL fragment (`/verify-email#token=…`), so it never reaches server logs or `Referer` headers; the SPA posts it to `verify-email/`. A reset token is also rejected if `password_changed_at > created_at`.

### 3.6 `SecurityEvent` (`security`)

Append-only audit log. Rows are never updated.

| Field | Notes |
|---|---|
| `id` | UUID |
| `user_id` | Nullable (unknown email on failed login) |
| `event_type` | See §9.2 |
| `occurred_at` | |
| `ip_address`, `user_agent` | |
| `correlation_id` | From middleware |
| `metadata` | JSONB, minimized; **never** passwords, tokens or full payloads |

**Index:** `(user_id, occurred_at DESC)`, `(event_type, occurred_at DESC)`. Retention per [AU-12].

### 3.7 `SigningKey` (`security`)

| Field | Notes |
|---|---|
| `kid` | varchar(64), PK |
| `algorithm` | `EdDSA` (Ed25519) [AU-8] |
| `public_jwk` | JSONB |
| `private_key_ref` | `env:VAR_NAME` (secret injected as env) or `file:/path/key.pem` (mounted secret, mode 0600); enforced by a CHECK constraint. Private key material is **not** stored in the DB |
| `status` | `next` \| `active` \| `retiring` \| `retired`; at most one `next` and one `active` (partial unique indexes) |
| `created_at`, `activated_at`, `retire_after`, `retired_at` | |

`kid` is the RFC 7638 JWK thumbprint of the public key.

### 3.8 `ServiceClient` (`security`) — [Decision AU-9]

| Field | Notes |
|---|---|
| `client_id` | varchar(64), PK, e.g. `billing-service` |
| `secret_hash` | Argon2 hash |
| `allowed_audiences` | text[]: services this client may call |
| `allowed_scopes` | text[], e.g. `entitlements:read` |
| `status`, `created_at`, `rotated_at` | |

### 3.9 `OutboxEvent` (`outbox`)

`id` (= `event_id`), `event_type`, `event_version`, `aggregate_id`, `payload` JSONB (full envelope), `created_at`, `published_at`, `attempts`, `last_error`. Index `(published_at) WHERE published_at IS NULL`.

### 3.10 ER overview

```text
User 1───* OAuthIdentity
User 1───* RefreshSession *───1 RefreshSession(parent)   [family_id groups rotations]
User 1───* EmailVerificationToken
User 1───* PasswordResetToken
User 1───* SecurityEvent (nullable user)
OAuthLoginState  (standalone, short-lived)
SigningKey       (standalone)
ServiceClient    (standalone)
OutboxEvent      (standalone)
```

---

## 4. Token design

### 4.1 Access token (JWT)

| Property | Value |
|---|---|
| Algorithm | EdDSA / Ed25519 [AU-8]; `kid` header always present |
| TTL | 10 minutes [AU-4] |
| Transport | `Authorization: Bearer` header; kept **in memory** by the SPA [AU-10] |
| Validation | Every service validates locally against JWKS (cached ≤ 10 min, refetched on unknown `kid`) |

Claims:

```json
{
  "iss": "https://auth.learndoot.example",
  "sub": "<user uuid>",
  "aud": ["learndoot-api"],
  "iat": 1766053800,
  "nbf": 1766053800,
  "exp": 1766054400,
  "jti": "<uuid>",
  "sid": "<refresh family_id>",
  "typ": "access",
  "amr": ["pwd"],
  "email_verified": true,
  "ver": 0
}
```

- **No email, name or roles** in the token (data minimization; roles are per organization and change).
- `sid` lets services and the gateway correlate a session and supports targeted revocation.
- `ver` = `User.token_version`. Services do **not** check it per request. Sensitive operations call Auth's introspection endpoint (§6.3) [AU-4].
- Audience `learndoot-api` is shared by all public APIs. Internal service tokens use per-service audiences (§4.3).

### 4.2 Refresh token and cookie

| Property | Value [AU-10] |
|---|---|
| Format | Opaque 256-bit random value, base64url |
| Cookie | `ld_rt`; `Path=/api/v1/auth/` (covers refresh and logout), `HttpOnly`, `Secure`, `SameSite=Strict`. A `__Host-` prefix is not used because it requires `Path=/` |
| Idle TTL | 14 days, sliding on each rotation [AU-4] |
| Absolute TTL | 60 days per family [AU-4] |
| Rotation | Every successful refresh issues a new token and marks the old one `rotated` |
| CSRF | `SameSite=Strict` plus a required custom header `X-Requested-With: learndoot-web` on `token/refresh/` and `logout/`. A cross-site form cannot send that header. Origin is checked against an allow-list |

**Why cookie + in-memory access token:** JavaScript cannot read the refresh token, which limits XSS to the current page lifetime, and access tokens are never written to storage. On page load the SPA calls `token/refresh/` to obtain an access token.

### 4.3 Service-to-service tokens [Decision AU-9]

OAuth2 client-credentials flow: `POST /internal/v1/auth/service-token/` with `client_id` and `client_secret` returns a JWT with `sub=<client_id>`, `typ=service`, `aud=<target service>`, `scope`, TTL 5 min. Caller services cache it until 60 s before expiry. When acting for a user, the caller forwards the user's access token in `X-On-Behalf-Of` **and** its own service token in `Authorization`. The receiver validates both and never trusts a bare user-id header.

### 4.4 Key rotation

1. Generate the new key as `next` and publish it in JWKS (consumers pre-cache it).
2. After ≥ JWKS cache TTL + 5 min, promote it to `active` and move the old key to `retiring` (still published).
3. After the max access-token TTL + clock skew (e.g. 30 min), move the old key to `retired` and remove it from JWKS.

Scheduled every 90 days, and on demand in an incident. The management command `rotate_signing_key` implements the steps: `generate` (step 1), `promote` (step 2; refuses before `SIGNING_KEY_PROMOTE_AFTER_SECONDS` unless `--force`), `retire` (step 3), plus `bootstrap` (first deploy or local dev: create and activate immediately) and `list`.

**Consumer validation:** every service uses `common/jwt_auth.py`, generated from `backend/shared/auth-client/jwt_auth.py` by `sync_shared.py` and checked in CI. It accepts only EdDSA, requires `kid`, and checks `iss`, `aud`, `exp`, `nbf` (30 s leeway), required claims and `typ=access`. JWKS is cached up to `JWKS_CACHE_SECONDS`, and an unknown `kid` triggers at most one refetch per 30 s. On fetch failure it keeps serving cached keys, and with no cached keys it fails closed. Auth validates its own tokens against its database instead of over HTTP.

---

## 5. Use cases and flows

Conventions: every write use case runs in `transaction.atomic()`; events go to the outbox in the same transaction; every outcome writes a `SecurityEvent`.

### 5.1 Register (email/password)

```text
Client → POST /auth/register/ {email, password, full_name}
  1. Throttle (IP, email)                                          429 on breach
  2. Normalize email; validate password policy (§7.1)              400
  3. If email exists → respond 202 identically (no enumeration) [AU-11]
     and emit auth.registration_attempt_existing_email so Notification can mail
     "someone tried to register with your email".
  4. Create User(status=active, email_verified_at=null)
  5. Create EmailVerificationToken; outbox auth.user_registered + auth.email_verification_requested
  6. 202 {"detail": "verification_email_sent"}
```

Sessions are **not** issued at registration. The user verifies first, then logs in [AU-11].

Implementation notes: password policy is validated before the existence check, so a weak password gets the same 400 whether or not the email is taken. The existing-account path runs one dummy Argon2 hash to match the create path's cost. A concurrent duplicate signup (unique-index violation) is treated as an existing account.

### 5.2 Verify email

`POST /auth/verify-email/ {token}`: hash, look up, check not expired, unconsumed and that the email still matches. Set `email_verified_at`, consume the token, emit `auth.user_email_verified`. The call is idempotent: an already-verified user with a consumed token gets 200 `already_verified`. `POST /auth/verify-email/resend/ {email}` is throttled and always answers 202.

### 5.3 Login (email/password)

```text
1. Throttle per IP and per email (§7.2)
2. Load user by lower(email). If missing → run a dummy hash (timing parity) → 401 invalid_credentials
3. If locked_until > now → 423 account_locked (generic message, includes retry-after)
4. Verify password. Failure → failed_login_count++, maybe lock → 401
5. status != active → 403 account_inactive
6. email_verified_at is null → 403 email_not_verified [AU-11]
7. If the hasher needs an upgrade → rehash
8. Reset failed_login_count; set last_login
9. Create RefreshSession (new family); mint access token
10. 200 {access_token, expires_in, user:{id,email,full_name,email_verified}} + Set-Cookie ld_rt
```

### 5.4 Google sign-in

Authorization-code flow with PKCE, handled server-side. The client never sees Google tokens.

```text
1. GET  /auth/google/start/?next=/student → create OAuthLoginState(state, verifier, nonce)
        → 302 to Google (scope "openid email profile", code_challenge S256, nonce)
2. Google → GET /auth/google/callback/?code&state
3. Look up state (hash), check unexpired/unconsumed → consume
4. Exchange code + verifier at Google token endpoint
5. Validate ID token: signature (Google JWKS), iss ∈ {accounts.google.com, https://accounts.google.com},
   aud = our client_id, exp, nonce, and email_verified == true (otherwise reject)
6. Resolve user:
   a. OAuthIdentity(google, sub) exists → that user
   b. else a user with lower(email) exists:
        - local email verified → link automatically [AU-5]
        - local email NOT verified → link, mark the email verified, and revoke all
          existing sessions and the password (set unusable) to remove pre-hijack risk [AU-5]
   c. else → create User(email_verified_at=now, unusable password) + OAuthIdentity
7. Same status checks as login (5.3 step 5)
8. Create RefreshSession(auth_method=google) → Set-Cookie ld_rt
9. 302 to {FRONTEND_ORIGIN}{redirect_after}. The SPA then calls token/refresh/ to get an access token
```

**Link while signed in:** `POST /auth/google/link/start/` (authenticated) uses the same flow with `intent=link`. It fails with `409 identity_in_use` if that Google `sub` belongs to another user.\
**Unlink:** `DELETE /auth/google/link/` is allowed only if the user has a usable password (no lockout from your own account).

### 5.5 Refresh (rotation + reuse detection)

```text
POST /auth/token/refresh/   (cookie ld_rt, header X-Requested-With)
1. Hash cookie → SELECT … FOR UPDATE on RefreshSession by token_hash
2. Not found → 401 (clear cookie)
3. status == rotated or revoked  → REUSE DETECTED:
       revoke whole family (reason reuse_detected), SecurityEvent refresh_token_reuse,
       outbox auth.sessions_revoked → 401
   Grace: if status == rotated and rotated_at > now - 20s and the child is unused,
          return the child's fresh token instead (handles concurrent tabs) [AU-4]
4. expires_at < now or family absolute TTL exceeded → mark expired → 401
5. User status/lock check → 401/403
6. Mark current rotated; insert child (same family_id, parent_id=current)
7. Mint access token → 200 + new cookie
```

Implementation notes (slice 4):
- **Grace:** only token hashes are stored, so the child's token cannot be returned. Within the grace window, while the child is still `active`, the live child is rotated and a new token is returned instead.
- **Reuse** means a `rotated` token presented outside the grace window. A `revoked` or `expired` token is plain `session_invalid` with no event, so a stale tab after logout does not raise a reuse alarm.
- **Lockout** is not checked on refresh. Failed password guesses must not end existing sessions, which would make lockout a denial-of-service lever.
- Revocation and expiry commit before the 401 is returned. `sessions_revoked` is emitted only when at least one active row was revoked; its data includes `family_ids`.
- One active row per family is enforced by a partial unique index.

### 5.6 Logout

- `POST /auth/logout/`: revoke the family of the presented cookie, clear the cookie, return 204. Idempotent.
- `POST /auth/logout-all/` (authenticated): revoke every active family of the user and bump `token_version`.
- Both emit `auth.sessions_revoked {user_id, family_ids|all, reason}`.

### 5.7 Password reset

```text
POST /auth/password/reset/ {email}          → always 202 (no enumeration), throttled
  if user exists, active and has an email → new PasswordResetToken; outbox auth.password_reset_requested
POST /auth/password/reset/confirm/ {token, new_password}
  validate token (unexpired, unconsumed, issued after password_changed_at)
  validate policy → set password, password_changed_at=now, consume token,
  revoke ALL sessions (reason password_reset), bump token_version,
  unlock account, outbox auth.password_changed → 204
```

The OAuth-only user case: reset is allowed and sets a first password (the email proves control).

### 5.8 Change password (authenticated)

`POST /auth/password/change/ {current_password, new_password}` → verify current → set → revoke all **other** families (keep the current `sid`) → bump `token_version` → emit `auth.password_changed`. Reauthentication is required: `current_password`, or a Google login within 5 min for OAuth-only users.

### 5.9 Me

- `GET /auth/me/` returns identity basics plus linked providers and whether a password is set.
- `PATCH /auth/me/` updates `full_name` only. Email change is a separate flow [AU-13].

### 5.10 Sessions management

- `GET /auth/sessions/` lists the user's active families (device, IP prefix, `auth_method`, last rotated).
- `DELETE /auth/sessions/{family_id}/` revokes one family. It may only target the user's own families.

### 5.11 Account deactivation and suspension

- `POST /auth/me/deactivate/` (user, reauth required).
- `POST /internal/v1/users/{id}/suspend|reinstate/` (platform admin through the admin API).

These follow §3.1 and emit `auth.user_deactivated` or `auth.user_suspended` / `auth.user_reinstated`. Data deletion or anonymization is a separate retention workflow [AU-12].

---

## 6. API contract summary

Base path `/api/v1/auth/`. JSON only. Errors use the platform error body:

```json
{ "error": { "code": "invalid_credentials", "message": "Email or password is incorrect.", "details": {}, "request_id": "…" } }
```

### 6.1 Public endpoints

| Method | Path | Auth | Throttle | Success | Notable errors |
|---|---|---|---|---|---|
| POST | `register/` | none | IP 10/h, email 3/h | 202 | 400 `validation_error`, 429 |
| POST | `verify-email/` | none | IP 30/h | 200 | 400 `token_invalid` / `token_expired` |
| POST | `verify-email/resend/` | none | email 3/h | 202 | 429 |
| POST | `login/` | none | §7.2 | 200 + cookie | 401 `invalid_credentials`, 403 `email_not_verified` / `account_inactive`, 423 `account_locked`, 429 |
| GET | `google/start/` | none | IP 30/h | 302 | 400 `invalid_redirect` |
| GET | `google/callback/` | none | — | 302 | 302 to frontend `/login?error=<code>` |
| POST | `google/link/start/` | access | user 10/h | 200 `{authorize_url}` | 409 `identity_in_use` |
| DELETE | `google/link/` | access | — | 204 | 409 `last_login_method` |
| POST | `token/refresh/` | cookie + header | IP 60/min | 200 + cookie | 401 `session_invalid` |
| POST | `logout/` | cookie + header | — | 204 | — |
| POST | `logout-all/` | access | — | 204 | 401 |
| POST | `password/reset/` | none | IP 10/h, email 3/h | 202 | 429 |
| POST | `password/reset/confirm/` | none | IP 20/h | 204 | 400 `token_invalid` / `password_policy` |
| POST | `password/change/` | access | user 10/h | 204 | 400 `password_policy`, 403 `reauth_required` |
| GET/PATCH | `me/` | access | — | 200 | 401 |
| POST | `me/deactivate/` | access + reauth | — | 204 | 403 |
| GET | `sessions/` | access | — | 200 | — |
| DELETE | `sessions/{family_id}/` | access | — | 204 | 404 |
| GET | `.well-known/jwks.json` | none | cacheable | 200 | — |

### 6.2 Internal endpoints (service token required, not routed by the gateway)

| Method | Path | Scope | Purpose |
|---|---|---|---|
| POST | `/internal/v1/auth/service-token/` | client credentials | Issue a service JWT [AU-9] |
| POST | `/internal/v1/auth/introspect/` | `tokens:introspect` | `{token}` → `{active, sub, sid, ver_current}`; used for sensitive operations [AU-4] |
| GET | `/internal/v1/users/{id}/` | `users:read` | `{id, email, full_name, status, email_verified}` |
| POST | `/internal/v1/users/lookup/` | `users:read` | Batch by IDs (≤ 100) |
| POST | `/internal/v1/users/{id}/suspend/` / `reinstate/` | `users:admin` | Platform admin actions |

### 6.3 Example: login

```http
POST /api/v1/auth/login/
Content-Type: application/json
X-Requested-With: learndoot-web

{"email": "asha@example.com", "password": "••••••••••••"}
```

```http
HTTP/1.1 200 OK
Set-Cookie: ld_rt=…; Path=/api/v1/auth/; HttpOnly; Secure; SameSite=Strict; Max-Age=1209600
X-Request-ID: 4f1c…

{"access_token": "eyJ…", "token_type": "Bearer", "expires_in": 600,
 "user": {"id": "d2c3…", "email": "asha@example.com", "full_name": "Asha", "email_verified": true}}
```


---

## 7. Security controls

### 7.1 Passwords

- Hasher: **Argon2id** (`argon2-cffi`) as primary, with PBKDF2 kept for verification only.
- Policy: min 10 chars, max 128, Django `CommonPasswordValidator`, `UserAttributeSimilarityValidator`, no composition rules (NIST 800-63B). Optional breached-password check (HIBP k-anonymity) [AU-6].
- Never logged, never returned, never sent in events.

### 7.2 Throttling and lockout

| Control | Default [AU-7] |
|---|---|
| Login per IP | 20 / 5 min |
| Login per email | 10 / 15 min |
| Lockout | 10 consecutive failures → `locked_until = now + 15 min`, doubling up to 24 h |
| Storage | Redis counters (`auth:` key prefix), with lockout state persisted on `User` |
| Gateway | Edge limit on `/api/v1/auth/` (5 r/s burst 10, scaffolded) |

Lockout must not become a denial-of-service lever: a successful password reset always unlocks.

### 7.3 Enumeration resistance

`register/`, `password/reset/` and `verify-email/resend/` return identical 202 responses. `login/` returns the generic `invalid_credentials` and equalizes timing with a dummy hash. Exception: `email_not_verified` after a **correct** password is acceptable.

### 7.4 Token and secret hygiene

- Every one-time token and refresh token is 256-bit random, stored as a SHA-256 hash and compared in constant time.
- `code_verifier` is encrypted at rest. Signing private keys live in the secret manager or env, never in the DB or logs.
- Access-token TTL is short, and revocation reaches access tokens through `token_version` and introspection for sensitive operations.

### 7.5 Redirect safety

`next` / `redirect_after` accept only relative paths matching `^/[A-Za-z0-9/_-]*$`. The frontend origin comes from config.

### 7.6 Threat summary

| Threat | Mitigation |
|---|---|
| Credential stuffing | IP and email throttles, lockout, optional breach check, security events |
| Refresh-token theft | HttpOnly cookie, rotation, family revocation on reuse, absolute TTL |
| XSS stealing tokens | No tokens in storage; access token in memory only; CSP at gateway (infra LLD) |
| CSRF on refresh/logout | SameSite=Strict, custom header, Origin allow-list |
| OAuth login CSRF / code injection | `state` + PKCE + `nonce`, single-use state |
| Account pre-hijack via unverified email | Login blocked until verified; Google link to an unverified local account resets password and sessions (§5.4) |
| Enumeration | Uniform responses and timing |
| Stale privileges after revocation | 10-min access TTL; introspection for sensitive operations; Organization roles never in the token |
| Key compromise | `kid` rotation runbook; emergency rotation revokes all keys |

---

## 8. Configuration

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | `auth_db` |
| `REDIS_URL` | Throttle and lockout counters |
| `RABBITMQ_URL` | Outbox publisher |
| `JWT_ISSUER` | `iss` claim |
| `JWT_AUDIENCE_PUBLIC` | `learndoot-api` |
| `JWT_KEY_DIR` | Where `rotate_signing_key generate` writes new private PEMs. The active key is chosen by DB status; its PEM is read via `private_key_ref` (`env:` or `file:`) |
| `SIGNING_KEY_PROMOTE_AFTER_SECONDS` / `SIGNING_KEY_RETIRE_AFTER_SECONDS` | Rotation timing: 900 / 1800 |
| `JWKS_MAX_AGE_SECONDS` | JWKS `Cache-Control` max-age: 300 |
| `AUTH_JWKS_URL`, `JWKS_CACHE_SECONDS`, `JWT_AUDIENCE`, `JWT_LEEWAY_SECONDS` | Consumer-side validation settings (all services) |
| `ACCESS_TOKEN_TTL_SECONDS` | 600 |
| `REFRESH_IDLE_TTL_DAYS` / `REFRESH_ABSOLUTE_TTL_DAYS` | 14 / 60 |
| `GOOGLE_OAUTH_CLIENT_ID` / `GOOGLE_OAUTH_CLIENT_SECRET` | Server only |
| `OAUTH_STATE_ENCRYPTION_KEY` | Fernet key for `code_verifier` |
| `FRONTEND_ORIGIN` | Redirect target and Origin allow-list |
| `AUTH_COOKIE_DOMAIN` / `AUTH_COOKIE_SECURE` | Cookie scoping (`Secure=false` only in local dev) |

**New dependencies (Auth only):** `PyJWT[crypto]` (or `joserfc`) for EdDSA, `argon2-cffi`, `requests` (Google token exchange), `cryptography`, `celery` and `redis` (outbox publisher, purge jobs, throttles).\
**Library choice [Decision AU-14]:** hand-rolled flows on PyJWT plus a small Google adapter are recommended over SimpleJWT and django-allauth. SimpleJWT's refresh model (JWT refresh, blacklist app) does not fit opaque rotating families. allauth is session- and template-oriented and heavy for a pure API service. Both remain viable if we accept their models.

---

## 9. Events

### 9.1 Published (outbox → exchange `auth.events`, topic)

| Event | Routing key | `data` | Consumers |
|---|---|---|---|
| `auth.user_registered` v1 | `auth.user_registered` | `user_id`, `auth_method` | Notification |
| `auth.email_verification_requested` v1 | … | `user_id`, `email`, `token_url` (single-use link), `expires_at` | Notification |
| `auth.user_email_verified` v1 | … | `user_id` | Organization (pending invitations) |
| `auth.password_reset_requested` v1 | … | `user_id`, `email`, `token_url` | Notification |
| `auth.password_changed` v1 | … | `user_id`, `reason` (`change` / `reset`) | Notification |
| `auth.sessions_revoked` v1 | … | `user_id`, `scope` (`family` / `all`), `reason` | Notification (on `reuse_detected`) |
| `auth.user_suspended` / `auth.user_reinstated` / `auth.user_deactivated` v1 | … | `user_id`, `reason` | Organization, Admission, Notification |
| `auth.registration_attempt_existing_email` v1 | … | `user_id` | Notification |

Data schemas: `backend/shared/event-contracts/schemas/auth/<name>.v1.schema.json`. Auth's tests validate every emitted event against the envelope and data schemas.

**Relay:** `outbox.publish_pending` (Celery beat, every 1 s) publishes in creation order to the durable topic exchange `auth.events` with publisher confirms, persistent delivery, `message_id = event_id` and routing key = event type. Rows are claimed with `SELECT … FOR UPDATE SKIP LOCKED`. A failed publish stops the batch (to keep order) and retries with exponential backoff capped at 300 s. If the broker is down, business writes still commit and events stay pending.

**Sensitive-data note:** the `token_url` in verification and reset events is a bearer secret. Options: (a) include it, restrict the queue to Notification only, and give it a short TTL; or (b) Notification calls Auth internally to fetch the link. **[Decision AU-15]**, with (a) recommended for simplicity together with strict broker ACLs. Envelope `tenant_id` is `null` for all Auth events.

### 9.2 Security event types (internal, not published)

`register`, `login_success`, `login_failure`, `account_locked`, `account_unlocked`, `oauth_login`, `oauth_linked`, `oauth_unlinked`, `refresh_rotated`, `refresh_token_reuse`, `logout`, `logout_all`, `session_revoked`, `password_reset_requested`, `password_reset_completed`, `password_changed`, `email_verified`, `user_suspended`, `user_reinstated`, `user_deactivated`, `service_token_issued`, `signing_key_rotated`.

### 9.3 Consumed

None. Auth is upstream of every other service.

---

## 10. Background jobs (Celery)

| Task | Schedule | Purpose |
|---|---|---|
| `outbox.publish_pending` | Continuous / every 1 s | Publish to RabbitMQ with confirms; mark published |
| `auth_sessions.expire_sessions` | Hourly | Mark `active` past `expires_at` as `expired` (convenience only; refresh always checks timestamps) |
| `oauth.purge_login_states` | Every 15 min | Delete expired or consumed states older than 1 h |
| `verification.purge_tokens` | Daily | Delete expired or consumed tokens older than 7 days |
| `security.purge_events` | Daily | Apply retention [AU-12] |

---

## 11. Failure handling and observability

| Failure | Behavior |
|---|---|
| DB unavailable | `/readyz` 503; login and refresh 503 `service_unavailable` |
| Redis unavailable | Throttles fail **closed** for login (503) and open for refresh to keep logged-in users working [AU-7] |
| RabbitMQ unavailable | Business writes still commit; outbox backlog grows; alert on age > 1 min |
| Google token endpoint down / timeout (5 s) | Redirect to `/login?error=provider_unavailable` |
| Concurrent refresh from two tabs | Row lock plus a 20 s grace window (§5.5) |
| Clock skew | Validators allow 30 s leeway on `nbf` / `exp` |

**Metrics:**
- `auth_login_total{result}`, `auth_refresh_total{result}`, `auth_refresh_reuse_total`
- `auth_lockouts_total`, `auth_oauth_total{result}`
- `auth_outbox_backlog`, `auth_outbox_oldest_age_seconds`
- p95 latency per endpoint

**Alerts:** reuse spike, login-failure spike per IP range, outbox age, JWKS fetch errors from consumers.

---

## 12. Test plan

| Level | Cases |
|---|---|
| Unit | Email normalization; password policy; token hashing; refresh expiry math (idle vs absolute); state machine transitions; JWT claim builder; redirect validator |
| Integration (DB) | Case-insensitive email uniqueness; `UNIQUE(provider, subject)`; rotation under `SELECT FOR UPDATE` with concurrent refreshes; outbox row written atomically with state change; token single use |
| API | Every endpoint: success, invalid input, unauthenticated, throttled, enumeration-uniform responses, error body shape, `X-Request-ID` echoed |
| Security | Reuse detection revokes the family; reset revokes all sessions; change password keeps the current session only; suspended user cannot refresh; tampered or foreign-`kid` / `alg=none` JWT rejected; expired JWT rejected; Google ID token with wrong `aud` / `iss` / `nonce` or `email_verified=false` rejected; open-redirect attempts rejected; CSRF header missing → 403 |
| Contract | OpenAPI schema snapshot; event payloads validate against `auth.*.v1` schemas and envelope v1; JWKS format |
| E2E (Playwright) | Register → verify → login; Google sign-in (mocked IdP); refresh on reload; logout; reset password |
| Load (Locust) | Login and refresh at target RPS; p95 < 200 ms excluding Argon2 cost |

---

## 13. Implementation slices

Done: 1, 2, 3, 4 (request-rate throttles arrive with slice 7; the DB-backed login lockout shipped with slice 4).

1. `User` migration `0002` (`status`, `full_name`, `email_verified_at`, lockout fields, `token_version`, `is_platform_admin`), Argon2 hasher, error-body exception handler.
2. Signing keys + JWKS + access-token minting and a shared validation snippet for other services.
3. Register / verify / resend + outbox + Celery publisher.
4. Login / refresh rotation / logout / logout-all / sessions list.
5. Password reset / change.
6. Google OAuth start / callback / link / unlink.
7. Throttling and lockout (Redis) + security events + metrics.
8. Internal APIs: service token, introspection, user lookup, suspend / reinstate.
9. Full test matrix, OpenAPI `auth.yaml`, event schemas, `auth-db.md`.

---

## 14. Decisions (accepted 2026-12-18)

| ID | Decision | Accepted outcome |
|---|---|---|
| AU-1 | Add `full_name` and `status` (`active` / `suspended` / `deactivated`) to `User`, replacing `is_active` | Yes |
| AU-2 | Platform admin flag on `User` (platform staff, not tenant roles) | `is_platform_admin` bool now; separate platform-roles table if more granularity is needed |
| AU-3 | Can a deactivated account be reactivated by the user? | Yes within 30 days through login + email confirmation; after that, retention rules apply |
| AU-4 | Token lifetimes and revocation | Access 10 min; refresh idle 14 d / absolute 60 d; `token_version` + introspection for sensitive operations; 20 s rotation grace |
| AU-5 | Google linking to an existing email account | Auto-link when Google `email_verified`; if the local email is unverified, also reset password and sessions; one Google identity per user |
| AU-6 | Password policy | Min 10, NIST-style, no password history; HIBP check optional (needs outbound network approval) |
| AU-7 | Throttle, lockout and token TTL values | As in §7.2 and §3.5; Redis failure: closed for login, open for refresh |
| AU-8 | JWT signing algorithm | EdDSA (Ed25519). RS256 is the fallback if a consumer library lacks EdDSA |
| AU-9 | Service-to-service auth | Client-credentials JWT issued by Auth (resolves SL-5) |
| AU-10 | Browser token transport and cookie path | Refresh in an HttpOnly `SameSite=Strict` cookie at `Path=/api/v1/auth/`; access in memory; custom CSRF header (resolves SL-4) |
| AU-11 | Require email verification before first login | Yes; registration does not issue a session |
| AU-12 | Retention of security events, sessions and IPs | Security events 1 year; revoked or expired sessions 90 days; IPs truncated after 30 days. Depends on launch markets [Open — HLD §15.5] |
| AU-13 | Email change flow | Phase 2: verify the new address, notify the old one, revoke sessions |
| AU-14 | Libraries | PyJWT + custom flows over SimpleJWT / allauth |
| AU-15 | Bearer links in events | Include the link in the event with strict broker ACLs |
