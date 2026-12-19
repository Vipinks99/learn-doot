# Learnदूत

Multi-tenant SaaS for coaching institutes and independent educators: discovery, admissions, program enrollment, payments, learning content, live classrooms, recordings and platform SaaS billing.

> **Status:** Phase 0 scaffold. Services expose health and OpenAPI endpoints only; domain features are being designed in the LLD documents under [`docs/`](docs/).

## Architecture

- **Microservices** (Python 3.12, Django 5.2, Django REST Framework). Each service owns its datastores and migrations.
- **API gateway:** Nginx. It is the only public entry point and routes `/api/v1/<prefix>/` to services.
- **Data:** PostgreSQL per service (PostGIS for Organization and Discovery). A service may own more than one datastore, one per purpose; see [Multiple datastores per service](#multiple-datastores-per-service).
- **Messaging:** RabbitMQ for domain events (transactional outbox). Redis for cache and short-lived data. Celery for background jobs.
- **Frontend:** a single React + TypeScript + Vite + MUI app with student, teacher, institute and admin areas.
- **Integrations (planned):** LiveKit (live classes), Mux or Cloudflare Stream (video), S3-compatible private storage.

| Service | Gateway prefix | Responsibility |
|---|---|---|
| auth | `/api/v1/auth/` | Global identity, credentials, Google OAuth, sessions/tokens |
| organization | `/api/v1/organizations/` | Tenants, staff membership and roles, branches |
| academic | `/api/v1/academics/` | Programs, curriculum, batches, schedules |
| admission | `/api/v1/admissions/` | Institute registration, program enrollment |
| billing | `/api/v1/billing/` | Pricing, payments, subscriptions, invoices, refunds, SaaS billing |
| classroom | `/api/v1/classrooms/` | Class sessions, LiveKit rooms, attendance |
| learning | `/api/v1/learning/` | Lectures, materials, assignments, quizzes, progress |
| media | `/api/v1/media/` | Uploads, processing, signed playback |
| discovery | `/api/v1/discovery/` | Public search read model, geo search |
| notification | `/api/v1/notifications/` | Email/SMS/push/in-app delivery |

## Repository layout

```text
backend/
  api-gateway/            Nginx config and Dockerfile
  services/<name>-service/
    config/               settings, urls, wsgi
    apps/<app>/           Django apps (domain modules)
    common/               correlation ID, JSON logging, health, DB router
    tests/
    requirements/         base.txt, dev.txt
    Dockerfile, manage.py, pyproject.toml
  shared/event-contracts/ event envelope JSON schema
frontend/web/             React + TS + Vite + MUI app
infrastructure/postgres/  local DB init (per-service roles and databases)
docs/                     HLD-derived LLD documents
.github/workflows/ci.yml  CI pipeline
docker-compose.yml        local development stack
```

## Quick start (Docker)

Prerequisites: Docker with Compose v2.

```bash
docker compose up --build
```

| URL | What |
|---|---|
| http://localhost:5173 | Web app (Vite dev server; proxies `/api` to the gateway) |
| http://localhost:8080/api/v1/auth/openapi/ | Example service OpenAPI schema through the gateway |
| http://localhost:8080/healthz | Gateway health |
| http://localhost:15672 | RabbitMQ management (`learndoot` / `dev`) |

Run migrations for a service:

```bash
docker compose exec auth-service python manage.py migrate
```

Local defaults (`dev` passwords, insecure secret key) are for development only. Override with `DJANGO_SECRET_KEY`, `POSTGRES_PASSWORD`, `SERVICE_DB_PASSWORD`, `RABBITMQ_USER` and `RABBITMQ_PASSWORD`.

## Working on a backend service without Docker

Requires Python 3.12+ and a reachable PostgreSQL (with PostGIS for organization and discovery, plus GDAL installed locally).

```bash
cd backend/services/auth-service
```

```bash
python -m venv .venv && . .venv/bin/activate && pip install -r requirements/dev.txt
```

```bash
export DJANGO_SECRET_KEY=dev DATABASE_URL=postgres://postgres:postgres@localhost:5432/auth_db
```

```bash
python manage.py migrate && python manage.py runserver
```

Checks run by CI:

```bash
ruff check . && ruff format --check . && python manage.py check && python manage.py makemigrations --check --dry-run && pytest
```

Each service exposes:

- `GET /healthz`: liveness.
- `GET /readyz`: readiness; checks every configured datastore.
- `GET /api/v1/<prefix>/openapi/`: OpenAPI 3 schema.

## Multiple datastores per service

| Variable | Meaning |
|---|---|
| `DATABASE_URL` | Primary transactional store (Django alias `default`) |
| `DATABASE_ALIASES` | Comma-separated extra aliases, e.g. `readmodel,saas` |
| `DATABASE_URL_<ALIAS>` | Connection URL for each extra alias |
| `DATABASE_APP_ROUTES` | App label to alias, e.g. `saas_billing=saas,search=readmodel` |

`common.db_router.AppLabelRouter` sends reads, writes and migrations for each app to its alias, and refuses relations across aliases. A datastore always belongs to exactly one service. A new engine type (search, time-series, document) needs an accepted decision first.

## Shared code across services

Services build standalone, so shared modules are copied rather than imported. Edit the canonical file under `backend/shared/` (for example `auth-client/jwt_auth.py`, which validates access tokens), then run:

```bash
python backend/shared/development-tools/sync_shared.py
```

CI fails if any service's copy is out of date.

## Frontend

```bash
cd frontend/web && npm ci && npm run dev
```

`VITE_PROXY_TARGET` (default `http://localhost:8080`) points the dev proxy at the gateway.

**Design system.** UI components come from the Learnदूत design system, vendored under `src/design-system/`:

- `tokens.json`: the design-system tokens. `npm run tokens` regenerates `tokens.css` from it, and `npm run tokens:check` runs in CI.
- `components.css`: the published component stylesheet, unmodified. App layout and phone-width rules live in `src/styles/app.css`.
- `components/*.tsx`: typed React ports of the published components, with the same markup and class names.
- `src/theme/theme.ts`: maps the same tokens into MUI. Bhagwa is a fill, never text: buttons use black text on `#ff6a00`, and orange text uses the darker `action-text` token.

**Auth.** The access token lives in memory only, and the refresh token is an HttpOnly cookie. On load the app calls `token/refresh/` to restore the session. Refreshes are single-flight, because a second concurrent refresh would look like token reuse. Pages: sign in, register, verify email (token read from the URL fragment), sessions.

Checks (CI): `npm run tokens:check`, `npm run typecheck`, `npm test` (Vitest), `npm run build`.

## Engineering rules

- No cross-service ORM relations, joins or database access. Use APIs, events or service-owned read models.
- Tenant scope and roles are enforced by the service owning the resource. Never trust client-supplied organization IDs, roles, payment status or entitlement.
- Money uses `Decimal` with an explicit currency. Instants are stored in UTC; schedules use IANA timezones.
- Events go through a transactional outbox, and consumers must be idempotent.
- Material changes to architecture, ownership, payments, security or business rules require an approved decision.

## Documentation

- [Service-level LLD](docs/service-lld/service-level-lld.md): boundaries, ownership, datastores, events and open decisions for every service.
- [Auth Service LLD](docs/service-lld/auth-service-lld.md): identity, tokens and sessions, OAuth, security controls.
- [Accepted decisions](docs/decisions/accepted-decisions.md): decision log.
