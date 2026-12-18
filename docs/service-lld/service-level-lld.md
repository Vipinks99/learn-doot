# Learnदूत — Service-Level LLD

**Status:** Proposed — for review\
**Date:** 2026-12-18\
**Baseline:** Coaching Platform HLD (approved) and LLD Roadmap\
**Scope:** Workstream 1. Boundaries, ownership, internal apps, use cases, aggregates, datastores, APIs, events, dependencies, authorization and failure handling for every service. Field-level schemas, OpenAPI documents and event JSON schemas belong to Workstreams 2–4.

Items marked **[Decision]** need confirmation before the matching feature is finalized. Items marked **[Open — HLD §15.x]** are existing open decisions; this document does not settle them.

---

## 1. Context map

```text
                         ┌──────────────┐
          identity ────► │ Auth         │  (upstream of everyone: user_id, token claims)
                         └──────┬───────┘
                                │ user_id
                         ┌──────▼───────┐
          tenant  ─────► │ Organization │  (tenant + staff membership/roles; upstream of all tenant-owned services)
                         └──┬────────┬──┘
                organization_id     membership_id
                 ┌──────────▼─┐    ┌─▼───────────┐
                 │ Academic   │    │ Discovery   │◄── public read model (conformist consumer of Org + Academic)
                 └──┬──────┬──┘    └─────────────┘
          program/batch   schedule
           ┌────────▼─┐  ┌──▼─────────┐
           │Admission │  │ Classroom  │
           └──┬────▲──┘  └──┬─────────┘
   enrollment │    │ payment│ recording
           ┌──▼────┴──┐  ┌──▼─────────┐
           │ Billing  │  │ Media      │
           └──┬───────┘  └──▲─────────┘
              │ entitlement │ asset refs
           ┌──▼─────────────┴─┐
           │ Learning          │
           └───────────────────┘
   Notification: downstream consumer of all domain events (published language = event envelope)
```

| Relationship | Pattern | Notes |
|---|---|---|
| Auth → all services | Open host service + published language (JWT claims) | Services validate tokens locally (issuer, audience, signature, expiry). |
| Organization → tenant-owned services | Customer/supplier | `organization_id` and `membership_id` are opaque UUID references. |
| Org / Academic → Discovery | Conformist, event-fed read model | Discovery never writes back. |
| Admission ↔ Billing | Partnership via saga (§4) | Admission owns enrollment state. Billing owns payment and subscription truth. |
| Admission + Billing → Learning / Media / Classroom | Customer/supplier for entitlement | See [Decision SL-1]. |
| Classroom → Media | Customer/supplier | Classroom requests recordings; Media owns the asset lifecycle. |
| All → Notification | Event consumer | Notification never blocks producers. |

## 2. Cross-cutting rules (all services)

1. **Database per service.** No cross-service ORM relations, joins, or reads or writes to another service's datastore. Remote IDs are plain `UUIDField` values, never `ForeignKey`.
2. **Per-purpose datastores.** A service may own more than one datastore, each serving one purpose (transactional, read model, analytics, search, cache). Every datastore still belongs to exactly one service. Rules:
   - The primary transactional store is PostgreSQL (`<service>_db`, Django alias `default`).
   - Each extra relational store is a separate Django database alias (`<service>_<purpose>_db`). Apps map to aliases through `DATABASE_APP_ROUTES` and `common.db_router.AppLabelRouter`. The router refuses relations across aliases.
   - A non-relational engine (search index, time-series, document store) requires an accepted decision record before provisioning. It must state its purpose, its source of truth, its rebuild path and its backup needs.
   - Redis is never a source of truth. Each service uses its own logical DB or key prefix.
   - A derived store (read model, search index) must be rebuildable from the source of truth or from events.
3. **Tenant scope.** Every tenant-owned row carries `organization_id`. Scope comes from server-side membership or relationship checks, never from client input alone.
4. **Layering.** View/serializer → use case (`services.py`) → domain rules → ORM/adapters. Complex reads go in `selectors.py`. Views stay thin.
5. **Events.** Writes that must publish an event use a transactional outbox in the same alias as the business change. Consumers deduplicate through an inbox table keyed on `event_id`. Envelope v1: `backend/shared/event-contracts/schemas/envelope.v1.schema.json`.
6. **Observability.** Every service exposes `/healthz` (liveness) and `/readyz` (checks every configured datastore), logs JSON with `correlation_id`, and propagates `X-Request-ID`.
7. **Time and money.** Instants are stored in UTC. Schedules use IANA timezone names. Money uses `Decimal` with an ISO 4217 currency code and travels as a decimal string in JSON.
8. **Default deny.** DRF default permission is `IsAuthenticated`. Public endpoints opt out explicitly.

### 2.1 Internal app naming adjustments (proposed)

| Roadmap name | Scaffolded name | Reason |
|---|---|---|
| Auth `sessions` | `auth_sessions` | Collides with the `django.contrib.sessions` app label. |
| Classroom `sessions` | `class_sessions` | Same collision; also clearer. |
| Organization `settings` | `org_settings` | Avoids confusion with `config/settings.py`. |

### 2.2 Datastore matrix (proposed defaults)

| Service | Primary (`default`) | Additional datastores — purpose | Status |
|---|---|---|---|
| Auth | PostgreSQL `auth_db` | Redis: login rate limits, short-lived verification state | Proposed |
| Organization | PostgreSQL + PostGIS `organization_db` | — | Proposed |
| Academic | PostgreSQL `academic_db` | — | Proposed |
| Admission | PostgreSQL `admission_db` | — | Proposed |
| Billing | PostgreSQL `billing_db` (ledger-grade, immutable history) | Optional `billing_reporting_db`: reconciliation/reporting replica | [Decision SL-2] |
| Classroom | PostgreSQL `classroom_db` | Optional time-series store for high-volume participant events | [Decision SL-3] |
| Learning | PostgreSQL `learning_db` | `learning_readmodel_db` or tables: entitlement read model | Depends on SL-1 |
| Media | PostgreSQL `media_db` (metadata only) | S3/R2 object storage: binaries; provider (Mux/CF Stream) holds video | Approved direction |
| Discovery | PostgreSQL + PostGIS `discovery_db` (read model) | Dedicated search engine later | [Open — HLD §15.5] |
| Notification | PostgreSQL `notification_db` | Redis: dedupe and throttle windows | Proposed |

---

## 3. Service catalogue

Each service follows the same template: purpose · owns / does not own · apps · aggregates · key use cases · APIs · events · dependencies · authorization · failure handling.

### 3.1 API Gateway (Nginx)

- **Owns:** routing, TLS termination (deployment), body-size limits (10 MB default), timeouts, edge rate limits, request-ID minting and propagation, security headers.
- **Does not own:** business data, business authorization, workflows.
- **Routes:** `/api/v1/{auth|organizations|academics|admissions|billing|classrooms|learning|media|discovery|notifications}/` route to the matching service. Service `/healthz` and `/readyz` are not exposed.
- **Trust rule:** strips client-supplied `X-User-Id`, `X-Organization-Id`, `X-Tenant-Id`, `X-Roles` and `X-Service-Identity`.
- **Failure:** an upstream that is down returns 502 for its prefix only. Upstreams are resolved per request, so the gateway starts without every service running.

### 3.2 Auth Service

- **Purpose:** global identity and authentication.
- **Owns:** users, credentials, OAuth identities, refresh sessions, verification and reset tokens, security events.
- **Does not own:** organization roles, student status, profile data beyond identity basics.
- **Apps:** `accounts`, `credentials`, `oauth`, `auth_sessions`, `verification`, `security`.
- **Aggregates:**
  - `User`: root, with `OAuthIdentity` and `RefreshSession` children.
  - `EmailVerificationToken` and `PasswordResetToken`: short-lived, single-use, stored hashed.
  - `SecurityEvent`: append-only.
- **Use cases:** register; log in; log in with Google (link or create); refresh with rotation (reuse of a rotated token revokes the session family); log out (revoke the session); log out of all sessions; verify email; request and confirm password reset; change password (revokes other sessions); get `me`.
- **APIs (public):** `POST register/`, `login/`, `google/`, `token/refresh/`, `logout/`, `verify-email/`, `password/reset/`, `password/reset/confirm/`; `GET me/`.
- **APIs (internal):** `GET /internal/v1/users/{id}/` (minimal identity); JWKS endpoint for public signing keys.
- **Publishes:** `auth.user_registered`, `auth.user_email_verified`, `auth.user_deactivated`, `auth.sessions_revoked`.
- **Consumes:** none.
- **Authorization:** public endpoints are rate limited per IP and per account. `me` returns only the caller's own record.
- **Failure:** the OAuth provider being down fails the login cleanly; email delivery is asynchronous through Notification. Rotation runs in a single transaction with a row lock on the session.
- **Scaffolded:** custom `User` (UUID PK, unique email with a case-insensitive constraint, no username, no role) with migration `0001`.
- **[Decision SL-4]** Token transport: refresh token in a `Secure; HttpOnly; SameSite=Lax` cookie scoped to `/api/v1/auth/`, and a short-lived access JWT (~10 min) held in memory. Recommended; to be confirmed in the security LLD.

### 3.3 Organization Service

- **Purpose:** tenants, staff membership and roles.
- **Owns:** `Organization`, `OrganizationMembership`, `OrganizationRoleAssignment`, `OrganizationInvitation`, `OrganizationBranch`, `PhysicalClassroom`, organization settings.
- **Does not own:** student registration (Admission), programs (Academic), pricing (Billing).
- **Apps:** `organizations`, `memberships`, `roles`, `invitations`, `branches`, `org_settings`.
- **Aggregates:**
  - `Organization`: root, with settings.
  - `OrganizationMembership`: root, with role assignments. Uniqueness: one active membership per (org, user).
  - `OrganizationInvitation`: hashed token, expiry, single use.
  - `OrganizationBranch`: root, with `PhysicalClassroom` children and a PostGIS point.
- **Use cases:** create an organization (the creator becomes `owner` in the same transaction); update profile; submit for verification; invite staff; accept or revoke an invitation; assign or revoke roles; suspend or remove a member; CRUD branches and classrooms; toggle public discovery visibility.
- **Invariants:** at least one active owner at all times; role assignments only on active memberships; an invitation is accepted only by the matching verified email.
- **APIs (public):** `organizations/` CRUD; `organizations/{id}/members/`, `.../invitations/`, `.../branches/`, `.../branches/{id}/classrooms/`; `invitations/{token}/accept/`.
- **APIs (internal):** `GET /internal/v1/organizations/{id}/members/{user_id}/` returns membership status and roles. This is the authoritative check for sensitive operations.
- **Publishes:** `organization.created`, `organization.updated`, `organization.public_profile_changed`, `organization.verified`, `organization.member_added`, `organization.member_removed`, `organization.roles_changed`, `organization.branch_changed`.
- **Consumes:** `auth.user_deactivated` (suspends that user's memberships).
- **Authorization:** RBAC (owner/admin/teacher/accountant/staff) plus membership in this organization. Admin rights to edit the organization are configurable per HLD §8.3.
- **Failure:** creation is atomic (organization, owner membership and outbox event together). Invitation emails go out asynchronously.

### 3.4 Academic Service

- **Purpose:** what is taught and when, as definitions.
- **Owns:** `Program`, `Subject`, `ProgramSubject`, `CourseModule`, `Batch`, `BatchTeacher`, `ClassSchedule`.
- **Does not own:** pricing (Billing), concrete sessions (Classroom), enrollments (Admission), lecture content (Learning).
- **Apps:** `programs`, `subjects`, `curriculum`, `batches`, `assignments`, `scheduling`.
- **Aggregates:**
  - `Program`: root, with subjects and modules; status `draft → published → archived`.
  - `Batch`: root, with teachers and schedules; must share its program's organization.
- **Use cases:** CRUD and publish/archive programs; manage curriculum ordering; create batches; assign or unassign teachers (validated against Organization membership with role `teacher`); define recurring schedules (RRULE-like rule, local times, IANA timezone, validity window).
- **APIs (public):** `academics/programs/`, `academics/programs/{id}/modules/`, `academics/subjects/`, `academics/batches/`, `academics/batches/{id}/teachers/`, `academics/batches/{id}/schedules/`.
- **APIs (internal):** program, batch and teacher-assignment lookup (`GET /internal/v1/batches/{id}/teachers/{membership_id}/`).
- **Publishes:** `academic.program_published`, `academic.program_updated`, `academic.program_archived`, `academic.batch_created`, `academic.batch_updated`, `academic.batch_teacher_assigned`, `academic.batch_teacher_unassigned`, `academic.schedule_updated`.
- **Consumes:** `organization.member_removed` and `organization.roles_changed` (flag or unassign affected teachers; exact policy per the Academic LLD).
- **Authorization:** owner/admin manage everything. Teachers may create programs only if configured (HLD §8.3) and manage only batches they are assigned to.
- **Failure:** teacher validation calls Organization synchronously with a timeout and fails closed.

### 3.5 Admission Service

- **Purpose:** student relationship with an institute and its programs.
- **Owns:** `StudentInstituteRegistration`, `Enrollment`, approval records, batch placement history.
- **Does not own:** payment truth (Billing), program definitions (Academic).
- **Apps:** `registrations`, `approvals`, `enrollments`, `placements`.
- **Aggregates:**
  - `StudentInstituteRegistration`: `pending_payment | pending_approval | active | suspended | cancelled`; fee snapshot and currency.
  - `Enrollment`: `pending | active | completed | cancelled`; references registration, program and an optional batch, all in the same organization.
- **Use cases:** register with an institute; approve or reject; enroll in a program (validates the program is published and the batch belongs to it); place in a batch or transfer; cancel; complete; apply payment outcomes from Billing events.
- **APIs (public):** `admissions/registrations/`, `admissions/registrations/{id}/approve/`, `admissions/enrollments/`, `admissions/enrollments/{id}/placement/`, `admissions/enrollments/{id}/cancel/`.
- **APIs (internal):** `GET /internal/v1/students/{user_id}/enrollments?organization_id=&program_id=` returns authoritative status.
- **Publishes:** `admission.registration_submitted`, `admission.registration_approved`, `admission.registration_activated`, `admission.registration_suspended`, `admission.enrollment_created`, `admission.enrollment_activated`, `admission.enrollment_cancelled`, `admission.enrollment_completed`, `admission.batch_placement_changed`.
- **Consumes:** `billing.payment_confirmed`, `billing.payment_failed`, `billing.refund_completed`, `billing.subscription_expired`, `billing.subscription_suspended`, `academic.program_archived`.
- **Authorization:** students act only on their own records. Owner/admin/staff manage registrations in their organization.
- **Open:** [Open — HLD §15.1] — whether registration is mandatory before enrollment, approval mode, enrolling without a batch, transfers, repeat enrollment, registration number scope.
- **Failure:** payment events are applied idempotently (inbox, plus state guards so `active` is never applied twice). Workflows stuck in `pending_*` past their SLA are surfaced by a reconciliation job.

### 3.6 Billing Service

- **Purpose:** money. Student payments, and separately platform SaaS billing.
- **Owns:** pricing, orders/payments, attempts, webhooks, subscriptions/periods, invoices, refunds, SaaS plans and subscriptions.
- **Does not own:** enrollment state (Admission), program definitions (Academic).
- **Apps:** `pricing`, `orders`, `payments`, `gateways`, `webhooks`, `subscriptions`, `invoices`, `refunds`, `saas_billing`.
- **Aggregates:**
  - `ProgramPricing`: versioned; snapshotted at purchase.
  - `Payment`: logical order, with immutable `PaymentTransaction` attempts.
  - `PaymentWebhookEvent`: unique per (provider, provider_event_id).
  - `StudentSubscription`: with immutable period records; renewal creates a new period.
  - `Invoice`: number unique per organization; immutable; corrected by credit note.
  - `Refund`.
  - SaaS: `SaaSPlan`, `OrganizationSaaSSubscription`, `SaaSInvoice`. These are isolated from student billing and may live in a separate alias ([Decision SL-2]).
- **Use cases:** configure pricing; create a payment order (idempotency key required); verify provider return server-side; process webhooks (verify signature, deduplicate, apply); open, renew or expire subscriptions; issue invoices; request and complete refunds; reconcile against the provider.
- **APIs (public):** `billing/pricing/`, `billing/orders/` (POST requires `Idempotency-Key`), `billing/orders/{id}/`, `billing/subscriptions/`, `billing/invoices/`, `billing/refunds/`.
- **APIs (provider):** `billing/webhooks/{provider}/`, unauthenticated but signature-verified.
- **APIs (internal):** `GET /internal/v1/entitlements?user_id=&organization_id=&program_id=` returns subscription validity at the current time.
- **Publishes:** `billing.payment_confirmed`, `billing.payment_failed`, `billing.subscription_activated`, `billing.subscription_renewed`, `billing.subscription_expired`, `billing.subscription_suspended`, `billing.subscription_cancelled`, `billing.refund_completed`, `billing.chargeback_received`, `billing.invoice_issued`, `billing.saas_subscription_changed`.
- **Consumes:** `admission.enrollment_created` (to bind order to enrollment), `admission.enrollment_cancelled`, `academic.program_archived` (deactivate pricing).
- **Authorization:** accountant/owner/admin see organization billing. Students see only their own orders, invoices and subscriptions. Webhooks trust only the signature.
- **Open:** [Open — HLD §15.2] — grace period, auto-renew, cancellation, refunds, chargebacks, one-time duration, tax, currencies, gateways.
- **Failure:** the payment state change and its outbox event commit atomically. Webhooks are acknowledged only after a durable write. A periodic reconciliation compares against the provider. Floats are never used for money.

### 3.7 Classroom Service

- **Purpose:** concrete class occurrences and live-room orchestration.
- **Owns:** `ClassSession`, `LiveRoom`, `ClassParticipant`, `ClassParticipantEvent`, `Attendance`, `Recording` (the session-side reference and request state).
- **Does not own:** schedules (Academic), media assets (Media), entitlement truth.
- **Apps:** `class_sessions`, `rooms`, `participants`, `attendance`, `recordings`, `controls`.
- **Aggregates:**
  - `ClassSession`: root; `scheduled → live → completed | cancelled`; delivery mode and interaction mode (`webinar | interactive`).
  - `LiveRoom`: LiveKit room identifier and state.
  - Participant events: append-only, unique provider event ID.
  - `Attendance`: derived per (session, student).
- **Use cases:** generate sessions from schedules (DST-correct UTC conversion); create ad-hoc sessions; start and end; join (authorize, then mint a short-lived LiveKit token with grants derived server-side); teacher controls (mute, remove, grant or revoke publish, screen share); ingest LiveKit webhooks; compute attendance across reconnects; request recording.
- **APIs (public):** `classrooms/sessions/`, `classrooms/sessions/{id}/start/`, `.../end/`, `.../join/`, `.../participants/`, `.../participants/{id}/permissions/`.
- **APIs (provider):** `classrooms/webhooks/livekit/` (signature-verified).
- **Publishes:** `classroom.session_scheduled`, `classroom.session_started`, `classroom.session_completed`, `classroom.session_cancelled`, `classroom.attendance_finalized`, `classroom.recording_requested`.
- **Consumes:** `academic.schedule_updated`, `academic.batch_teacher_assigned`, `academic.batch_teacher_unassigned`, `media.recording_ready`, `media.processing_failed`, plus entitlement signals per SL-1.
- **Authorization (join):** the teacher must be assigned to the batch; the student must hold an active enrollment and a valid entitlement; the session must be joinable within its window; grants must match the mode. The client never chooses its role.
- **Open:** [Open — HLD §15.3] — join window, limits, student screen share, MVP features, recording consent and retention, attendance threshold.
- **Failure:** LiveKit unavailable → join fails with a retryable error. Webhooks are deduplicated. Attendance is recomputable from events.

### 3.8 Learning Service

- **Purpose:** content structure and learner activity.
- **Owns:** `Lecture`, `StudyMaterial`, `Assignment`, `AssignmentSubmission`, `Quiz`, `QuizQuestion`, `QuizAttempt`, `StudentProgress`.
- **Does not own:** video assets (Media), entitlements (Billing/Admission), curriculum modules (Academic; referenced by ID).
- **Apps:** `lectures`, `materials`, `assignments`, `quizzes`, `progress`, `activities`.
- **Aggregates:** `Lecture` (references a module and a media asset); `Assignment` with submissions; `Quiz` with questions and attempts; `StudentProgress`, unique per (enrollment, resource).
- **Use cases:** author and publish lectures and materials; issue signed material URLs after an entitlement check; create assignments, submit, grade; take quizzes (server-side scoring); track progress.
- **APIs (public):** `learning/lectures/`, `learning/materials/`, `learning/materials/{id}/access/`, `learning/assignments/`, `.../submissions/`, `learning/quizzes/`, `.../attempts/`, `learning/progress/`.
- **Publishes:** `learning.lecture_published`, `learning.assignment_created`, `learning.assignment_submitted`, `learning.assignment_graded`, `learning.quiz_attempt_completed`.
- **Consumes:** `media.recording_ready`, `media.processing_failed`, plus entitlement events per SL-1.
- **Authorization:** teachers act only on assigned batches and programs; students only on their own submissions and progress and only for entitled content. Cached entitlement has a bounded TTL.
- **Open:** [Open — HLD §15.4] — PDF preview and download policy.

### 3.9 Media Service

- **Purpose:** media metadata, uploads, processing and secure playback.
- **Owns:** `VideoAsset`, `MediaUpload`, `MediaProcessingJob`, `PlaybackSession`, recording asset lifecycle, private object metadata.
- **Does not own:** lecture structure (Learning), session lifecycle (Classroom), video binaries (provider or object storage).
- **Apps:** `assets`, `uploads`, `processing`, `playback`, `recordings`, `storage`.
- **Use cases:** create a direct upload (provider-signed URL); track processing through provider webhooks; ingest recordings from Classroom; authorize playback (entitlement check, then a short-lived signed token); delete per retention policy.
- **APIs (public):** `media/uploads/`, `media/assets/{id}/`, `media/playback/` (POST returns a signed token).
- **APIs (provider):** `media/webhooks/{provider}/`.
- **Publishes:** `media.asset_ready`, `media.recording_ready`, `media.processing_failed`, `media.asset_deleted`.
- **Consumes:** `classroom.recording_requested`, `billing.subscription_expired` and `billing.refund_completed` (revoke active playback sessions where the provider supports it).
- **Authorization:** upload is limited to staff of the owning organization; playback requires current entitlement, checked on every token request.
- **Open:** [Open — HLD §15.4] — provider choice, DRM, watermarking, retention.
- **Recording split with Classroom:** Classroom records that a session's recording was requested and links to `asset_id`. Media owns the asset, its processing and its retention.

### 3.10 Discovery Service

- **Purpose:** public search, as a read model only.
- **Owns:** `PublicOrganization`, `PublicProgram`, `Category`, `Tag`, location index.
- **Does not own:** any authoritative organization or program data.
- **Apps:** `organizations`, `programs`, `categories`, `locations`, `search`.
- **Use cases:** project public organizations and programs from events; search nearby (PostGIS `ST_DWithin`), by city, region, country or worldwide; filter by category and tag; rank results.
- **APIs (public, anonymous allowed):** `discovery/organizations/`, `discovery/programs/`, `discovery/categories/`.
- **Publishes:** none.
- **Consumes:** `organization.public_profile_changed`, `organization.verified`, `organization.branch_changed`, `academic.program_published`, `academic.program_updated`, `academic.program_archived`.
- **Authorization:** exposes only data that is public, approved and published. It never projects private contact details.
- **Failure:** the read model rebuilds from a full resync (internal APIs of Org and Academic) plus event replay. Data may be stale but is never authoritative.

### 3.11 Notification Service

- **Purpose:** delivery of notifications.
- **Owns:** `Notification` (in-app), `NotificationPreference`, `EmailDelivery`, `PushSubscription`, `DeliveryAttempt`, templates.
- **Does not own:** business decisions about *when* something happens.
- **Apps:** `notifications`, `preferences`, `email`, `sms`, `push`, `templates`, `deliveries`.
- **Use cases:** map domain events to templates; respect user preferences; dispatch through provider adapters with retry and backoff; list and mark in-app notifications read.
- **APIs (public):** `notifications/` (list or mark own), `notifications/preferences/`, `notifications/push-subscriptions/`.
- **Consumes:** `auth.*` (verification and reset emails), `organization.member_added`, `admission.*`, `billing.*`, `classroom.session_scheduled` and `classroom.session_started`, `learning.assignment_*`, `media.recording_ready`.
- **Publishes:** none (optionally `notification.delivery_failed` for operations).
- **Failure:** never blocks producers. Permanent failures land in the DLQ and on a dashboard.

---

## 4. Key cross-service workflows

### 4.1 Program purchase (saga, choreographed)

1. Student → Admission `POST enrollments/`. The enrollment is created as `pending`; `admission.enrollment_created` is emitted.
2. Student → Billing `POST orders/` (with `Idempotency-Key`). Billing validates the enrollment through Admission's internal API, snapshots the price, and creates the `Payment`.
3. The provider checkout completes. Billing verifies the result through the server-side return and the signed webhook, then commits payment state and the outbox event in one transaction.
4. `billing.payment_confirmed` → Admission applies the admission policy, sets the enrollment `active`, and emits `admission.enrollment_activated`. Billing opens the subscription period and emits `billing.subscription_activated`.
5. Learning, Media and Classroom update their entitlement view (SL-1). Notification confirms to the student.
6. Compensation: payment fails → the enrollment stays `pending` and becomes cancellable. Refund or chargeback → the revocation policy applies ([Open — HLD §15.2]).
7. Duplicate or out-of-order events are no-ops through the inbox and state guards. A reconciliation job flags workflows stuck past their SLA.

### 4.2 Classroom join

Client → Classroom `join/` → Classroom checks the session state and window → teacher assignment (Academic internal API or local read model) or student entitlement (SL-1) → mints a LiveKit token with server-derived grants (TTL ≤ 10 min) → returns token and room.

### 4.3 Protected playback

Client → Media `playback/` → Media checks that the asset belongs to an entitled program (SL-1) → issues a provider-signed token with a short TTL → future requests are re-checked every time.

---

## 5. Proposed decisions

| ID | Decision | Options | Recommendation | Affects |
|---|---|---|---|---|
| SL-1 | Entitlement authority | (a) Each consumer calls Admission and Billing internal APIs on every check; (b) Billing owns an `entitlements` projection (consuming Admission events) and exposes one internal API, and consumers keep a short-TTL cache; (c) each consumer builds its own event-fed read model | **(b)**: one authoritative answer; cache TTL ≤ 60 s; consumers fail closed | Billing, Admission, Learning, Media, Classroom |
| SL-2 | SaaS billing isolation | Same `billing_db` with a separate app vs a separate `billing_saas_db` alias | Separate alias inside Billing; the scaffold supports it through `DATABASE_ALIASES` | Billing |
| SL-3 | Participant-event store | PostgreSQL table (partitioned) vs a dedicated time-series DB | PostgreSQL with monthly partitions until volume justifies otherwise | Classroom |
| SL-4 | Browser token transport | HttpOnly refresh cookie plus in-memory access token vs bearer tokens in storage | **Accepted** (via AU-10): HttpOnly cookie plus in-memory access token | Auth, frontend, gateway |
| SL-5 | Service-to-service auth | Client-credentials JWT from Auth vs mTLS vs shared HMAC | **Accepted** (via AU-9): client-credentials JWT with audience per service; mTLS later at the infrastructure layer | All |
| SL-6 | Frontend server-state library | TanStack Query vs RTK Query | TanStack Query (not installed until confirmed) | Frontend |
| SL-7 | App renames in §2.1 | Keep roadmap names vs renamed | Renamed (the collision is a real Django label conflict) | Auth, Classroom, Organization |

---

## 6. Scaffold status (this commit)

| Item | State |
|---|---|
| 10 Django/DRF services with config, apps, common (correlation ID, JSON logging, health, DB router), tests, Dockerfile, pinned requirements | Done |
| Multi-datastore support per service (`DATABASE_ALIASES`, `DATABASE_APP_ROUTES`, readiness over all aliases) | Done |
| Auth custom `User` model and migration `0001` | Done |
| Nginx gateway (routing, request ID, rate limits, header stripping) | Done |
| Docker Compose: PostGIS, RabbitMQ, Redis, 10 services, gateway, web | Done |
| Postgres init: per-service role and database, PostGIS where needed | Done |
| Event envelope v1 JSON schema | Done |
| Single React + TS + Vite + MUI app with student/teacher/institute/admin areas | Done |
| GitHub Actions: per-service lint/check/migrations/tests, frontend build, nginx and compose validation | Done |
| Outbox/inbox, service-to-service auth, domain models beyond `User` | Pending (Workstreams 2–5) |
