# Accepted decisions

Decision log for the Learnदूत LLD program (Roadmap §12.6). Each entry records the outcome, rationale and affected specifications. Superseding a decision requires a new entry.

## 2026-12-18 — Auth Service (AU-1 … AU-15)

Source: [`auth-service-lld.md`](../service-lld/auth-service-lld.md) §14. Accepted as recommended.

| ID | Decision | Outcome | Rationale | Affects |
|---|---|---|---|---|
| AU-1 | User profile and status fields | Add `full_name`, `status` (`active` / `suspended` / `deactivated`); replace `is_active` with a derived property | Explicit lifecycle states; no data exists yet, so migration `0002` is safe | Auth DB, `me` API |
| AU-2 | Platform admin identity | `is_platform_admin` boolean on `User`; tenant roles stay in Organization | Keeps platform staff separate from organization RBAC | Auth, admin API |
| AU-3 | Self-reactivation | Allowed within 30 days via login + email confirmation | Recoverable mistakes without support load; retention applies afterwards | Auth |
| AU-4 | Token lifetimes / revocation | Access 10 min; refresh idle 14 d, absolute 60 d; `token_version` + introspection for sensitive operations; 20 s rotation grace | Short exposure window with practical UX; handles concurrent tabs | Auth, all consuming services |
| AU-5 | Google account linking | Auto-link on Google `email_verified`; for an unverified local email, also reset password and revoke sessions; one Google identity per user | Prevents account pre-hijack while avoiding duplicate identities | Auth |
| AU-6 | Password policy | Min 10 chars, NIST 800-63B style, no history; breach check optional (needs network approval) | Modern guidance; avoids composition rules | Auth |
| AU-7 | Throttles, lockout, token TTLs | As in Auth LLD §7.2 and §3.5; Redis outage: fail closed for login, open for refresh | Brute-force protection without locking out active users | Auth, gateway |
| AU-8 | JWT signing algorithm | EdDSA (Ed25519); RS256 fallback | Small, fast keys; JWKS-based validation | Auth, all consumers |
| AU-9 | Service-to-service auth | Client-credentials JWT issued by Auth, per-service audience | Single identity system; closes SL-5 | All services |
| AU-10 | Browser token transport | Refresh in HttpOnly `SameSite=Strict` cookie at `Path=/api/v1/auth/`; access token in memory; custom CSRF header | No tokens readable by JavaScript or stored at rest; closes SL-4 | Auth, frontend, gateway |
| AU-11 | Email verification before login | Required; registration issues no session | Prevents unverified-email abuse and pre-hijack | Auth, frontend |
| AU-12 | Retention | Security events 1 year; ended sessions 90 days; IPs truncated after 30 days; revisit per launch markets (HLD §15.5) | Audit needs vs data minimization | Auth, compliance |
| AU-13 | Email change | Deferred to phase 2 (verify new address, notify old, revoke sessions) | Not needed for MVP | Auth |
| AU-14 | Auth libraries | PyJWT + custom flows; no SimpleJWT / django-allauth | Opaque rotating refresh families don't fit those libraries' models | Auth dependencies |
| AU-15 | Bearer links in events | Include single-use link in event payload; restrict queue to Notification via broker ACLs | Simplest delivery path; exposure limited by short TTL and ACLs | Auth, Notification, RabbitMQ config |
