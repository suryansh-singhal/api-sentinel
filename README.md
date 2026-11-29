<div align="center">

# 🛡️ API Sentinel

**API monitoring & health-check platform** — track uptime and latency of your HTTP endpoints, get incidents and email alerts the moment something breaks.

![CI](https://github.com/suryansh-singhal/api-sentinel/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![Redis](https://img.shields.io/badge/Redis-7-DC382D?logo=redis&logoColor=white)
![Celery](https://img.shields.io/badge/Celery-37814A?logo=celery&logoColor=white)
![Docker](https://img.shields.io/badge/Docker_Compose-2496ED?logo=docker&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green)

![Dashboard](docs/screenshots/01-dashboard.png)

</div>

## Overview

API Sentinel continuously checks the HTTP endpoints you register, stores every result in PostgreSQL, and turns raw checks into something actionable: uptime percentages, latency charts, **incidents** that open after consecutive failures and close on recovery, and **email alerts** for both events.

It is a full-stack, production-style project: a layered FastAPI backend, Celery workers driven by Redis, Alembic migrations, a React + TypeScript dashboard, and a one-command Docker Compose setup. Special attention went to the parts that are hard to get right in a monitoring tool — **SSRF protection**, **non-overlapping scheduled checks** and **race-safe incident creation**.

## Features

| Area | What you get |
|---|---|
| **Auth** | Registration & login, Argon2id password hashing, JWT bearer tokens, per-user data isolation (other users' resources return `404`) |
| **Endpoint management** | Add / edit / delete / pause / resume; method, interval, timeout, expected status (`200`, `200-299`, `2xx`, `200,404`), headers, body, tags, failure threshold |
| **Monitoring engine** | Celery beat + workers; response-time measurement; timeout, DNS, TLS and connection-error classification; Redis lock so one endpoint's checks never overlap |
| **History** | Every check stored (timestamp, success, status code, latency, error); paginated, filterable, sortable; automatic retention purge |
| **Analytics** | Healthy / unhealthy / paused counts, uptime %, average & p95 latency, time-series with automatic bucketing, date-range presets (1h → 90d) |
| **Incidents** | Opened after *N* consecutive failures, resolved on recovery, with duration and failure reason. A partial unique index guarantees **one open incident per endpoint**, even under races |
| **Alerts** | SMTP email on incident opened / recovered, delivery audit log, “Send test email”. Optional — the app works without SMTP |
| **Security** | SSRF defence, rate limiting, encrypted-at-rest request headers (masked in API responses), no secrets in logs, uniform error envelope |
| **UI** | Dark / light theme, toasts, confirmation dialogs, loading / empty / error states, responsive layout, interactive Recharts graphs |

## Screenshots

| | |
|---|---|
| ![Endpoints](docs/screenshots/02-endpoints.png) **Endpoint list** — search, status filter, pause / edit / delete | ![Add endpoint](docs/screenshots/04-add-endpoint.png) **Add endpoint** — validated form with SSRF hint |
| ![Endpoint details](docs/screenshots/03-endpoint-details.png) **Endpoint details** — uptime, avg & p95 latency, config | ![Incidents](docs/screenshots/05-incidents.png) **Incidents** — open / resolved outages with duration & reason |
| ![Charts](docs/screenshots/07-analytics-charts.png) **Analytics** — response-time and uptime history | ![Settings](docs/screenshots/08-settings-notifications.png) **Settings** — SMTP status & notification log |

<details>
<summary>More screenshots</summary>

![Endpoint with incident](docs/screenshots/06-endpoint-details-incidents.png)
![Swagger UI](docs/screenshots/09-api-docs.png)

</details>

## Architecture

```mermaid
flowchart LR
    B[Browser] -->|:8081| N[Nginx + React SPA]
    N -->|/api| A[FastAPI :8000]
    A --> P[(PostgreSQL)]
    A -->|enqueue manual checks| R[(Redis)]
    S[Celery beat] -->|dispatch due checks| R
    R --> W[Celery workers]
    W -->|HTTP checks| T[Target APIs]
    W --> P
    W -.->|alerts| M[SMTP server]
```

1. **Beat** runs `dispatch_due_checks` every few seconds. It *atomically claims* due endpoints with a conditional `UPDATE … WHERE next_check_at <= now`, so concurrent dispatchers can never queue the same check twice.
2. A **worker** takes a per-endpoint Redis lock, performs the request, then stores the result and updates the incident state machine in a single row-locked transaction.
3. Incident open / resolve enqueues a notification task *after* commit — alerting failures can never break monitoring.

**Backend layering:** `api` (routes, dependencies) → `services` (business logic) → `repositories` (queries) → `models`; plus `schemas` (Pydantic), `core` (config, security, errors), `workers` (Celery) and `utils` (SSRF, headers, status-code parsing).

## Tech stack

- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2.0, Pydantic v2, Alembic, PostgreSQL 16, Redis 7, Celery, httpx, Argon2, PyJWT
- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS, Recharts, Axios, React Router
- **Infra & tooling:** Docker, Docker Compose, Nginx, Pytest, Vitest, Ruff, GitHub Actions

## Project structure

```
api-sentinel/
├── backend/
│   ├── app/
│   │   ├── api/            # routers, dependencies, error handlers
│   │   ├── core/           # config, tokens, passwords, rate limiting, logging
│   │   ├── models/         # SQLAlchemy models
│   │   ├── schemas/        # Pydantic request/response models
│   │   ├── services/       # business logic (monitoring, incidents, notifications…)
│   │   ├── repositories/   # database queries
│   │   ├── workers/        # Celery app and tasks
│   │   ├── utils/          # SSRF guard, header & status-code helpers
│   │   └── scripts/        # demo-data seeder
│   ├── alembic/            # migrations (tables are never auto-created at startup)
│   └── tests/
├── frontend/
│   └── src/{components,pages,hooks,services,context,types,utils}/
├── docs/screenshots/
├── docker-compose.yml
├── .env.example
└── .github/workflows/ci.yml
```

## Quick start (Docker)

Requires [Docker Desktop](https://www.docker.com/products/docker-desktop/) (or Docker Engine + Compose).

```bash
git clone https://github.com/<suryansh-singhal>/api-sentinel.git
cd api-sentinel
cp .env.example .env        # Windows PowerShell: copy .env.example .env
docker compose up --build
```

| URL | What |
|---|---|
| http://localhost:8081 | Web UI |
| http://localhost:8000/api/docs | Swagger UI (OpenAPI JSON at `/api/openapi.json`) |
| http://localhost:8000/api/health/ready | Readiness probe (database + Redis) |

A one-shot `migrate` service applies `alembic upgrade head` before the API, worker and beat start. PostgreSQL data persists in the `postgres_data` volume.

**Try it with demo data** (login `demo@apisentinel.dev` / `Demo12345`):

```bash
docker compose exec backend python -m app.scripts.seed_demo
```

## Local development (without Docker for the app)

```bash
docker compose up -d postgres redis

# Backend
cd backend
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
export DATABASE_URL=postgresql+psycopg://sentinel:sentinel@localhost:5432/sentinel   # PowerShell: $env:DATABASE_URL="..."
alembic upgrade head
uvicorn app.main:app --reload                                  # API    http://localhost:8000
celery -A app.workers.celery_app worker -l info                # worker (new terminal; on Windows add: -P solo)
celery -A app.workers.celery_app beat -l info                  # beat   (new terminal)

# Frontend
cd ../frontend
npm install
npm run dev                                                    # UI     http://localhost:5173 (proxies /api → :8000)
```

> The compose file does not publish Postgres/Redis ports by default. For local development, add `ports: ["5432:5432"]` to `postgres` and `["6379:6379"]` to `redis`.

## Configuration

All settings come from environment variables; see [`.env.example`](.env.example) for the full, commented list.

| Variable | Default | Purpose |
|---|---|---|
| `APP_ENV` | `development` | `production` enforces a strong `SECRET_KEY` |
| `SECRET_KEY` | dev key (dev only) | JWT signing key — **required (≥ 32 chars) in production** |
| `ENCRYPTION_KEY` | derived from `SECRET_KEY` | Fernet key for stored request headers |
| `DATABASE_URL` / `REDIS_URL` | local services | Connections |
| `DEFAULT_INTERVAL_SECONDS` / `MIN_…` / `MAX_…` | 60 / 30 / 86400 | Monitoring interval bounds |
| `DEFAULT_FAILURE_THRESHOLD` | 3 | Consecutive failures before an incident opens |
| `RESULT_RETENTION_DAYS` | 30 | Old results are purged nightly |
| `ALLOW_PRIVATE_TARGETS` | `false` | Disables SSRF blocking (trusted self-hosting only) |
| `SMTP_*` | empty | Email alerts |

Generate a secret key: `python -c "import secrets; print(secrets.token_urlsafe(48))"`

### Enabling email alerts

Set `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM_EMAIL` (plus `SMTP_USERNAME` / `SMTP_PASSWORD` if required) in `.env`, then `docker compose up -d`. Use `SMTP_USE_TLS=true` for port 587 (STARTTLS) or `SMTP_USE_SSL=true` for port 465. Verify with **Settings → Send test email**. Without SMTP the app works normally and alerts are recorded as *skipped* in the delivery log (see the Settings screenshot).

## SSRF protection

Because the service requests user-supplied URLs, it:

- accepts only `http`/`https` and rejects embedded credentials, control characters and over-long URLs;
- blocks `localhost`, `.local` / `.internal`-style names, private, loopback, link-local, CGNAT, multicast and reserved ranges, and cloud-metadata addresses — including IPv4-mapped, 6to4, Teredo and NAT64 IPv6 forms;
- resolves DNS and rejects the target if **any** answer is non-public;
- re-validates at **every check and every redirect hop**, follows redirects manually (max 5), and **connects to the validated IP** (sending the original hostname as `Host`/SNI) to close the DNS-rebinding window;
- never downloads response bodies and drops sensitive headers on cross-host redirects.

**Limitations:** hostnames that don't resolve at save time are accepted (the API may not be live yet) and are validated again on every run; network-level egress filtering is still recommended as defence in depth in production.

## API

Interactive docs are served at `/api/docs` (Swagger) and `/api/redoc`.

```bash
API=http://localhost:8000/api/v1

curl -s -X POST $API/auth/register -H 'Content-Type: application/json' \
  -d '{"email":"me@example.com","password":"Str0ngPassw0rd"}'

TOKEN=$(curl -s -X POST $API/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"me@example.com","password":"Str0ngPassw0rd"}' | python -c 'import sys,json;print(json.load(sys.stdin)["access_token"])')

curl -s -X POST $API/endpoints -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"name":"GitHub","url":"https://api.github.com/zen","interval_seconds":60,"expected_status":"200"}'

curl -s "$API/endpoints?status=down&sort_by=name&order=asc" -H "Authorization: Bearer $TOKEN"
curl -s "$API/endpoints/1/results?success=false&page_size=10"  -H "Authorization: Bearer $TOKEN"
curl -s "$API/analytics/summary?range=7d"                     -H "Authorization: Bearer $TOKEN"
```

Lists return `{ items, total, page, page_size, pages }`; errors return `{ "error": { "code", "message", "details", "request_id" } }`.

| Area | Routes |
|---|---|
| Auth | `POST /auth/register`, `/auth/login`, `/auth/token` |
| Users | `GET` / `PATCH /users/me`, `POST /users/me/password` |
| Endpoints | `GET` / `POST /endpoints`, `GET` / `PATCH` / `DELETE /endpoints/{id}`, `POST …/pause`, `…/resume`, `…/check`, `GET …/results`, `GET …/stats` |
| Incidents | `GET /incidents`, `GET /incidents/{id}` |
| Analytics | `GET /analytics/summary`, `/analytics/timeseries`, `/analytics/endpoints` |
| Notifications | `GET /notifications/status`, `/notifications/logs`, `POST /notifications/test` |

## Database schema

```mermaid
erDiagram
    users ||--o{ monitored_endpoints : owns
    monitored_endpoints ||--o{ check_results : has
    monitored_endpoints ||--o{ incidents : has
    monitored_endpoints ||--o{ endpoint_tags : tagged
    users ||--o{ notification_logs : receives
```

Highlights: unique `(user_id, name)`; composite indexes on `(endpoint_id, checked_at)` and `(is_paused, next_check_at)`; CHECK constraints on enum-like columns; partial unique index `uq_incidents_one_open_per_endpoint`; `ON DELETE CASCADE` from users and endpoints; request headers stored Fernet-encrypted.

```bash
cd backend
alembic upgrade head                              # apply migrations
alembic revision --autogenerate -m "describe"     # after changing models
alembic downgrade -1                              # roll back one step
```

## Testing

```bash
# Backend: in-memory SQLite, mocked HTTP transport and fake DNS — no network needed
cd backend
pip install -r requirements-dev.txt
pytest

# Frontend
cd frontend
npm install
npm test
npm run typecheck
```

The backend suite covers registration, login and auth failures, endpoint CRUD and validation, SSRF rejection, user data isolation, health-check success / failure / timeout / DNS / redirect handling, incident creation, de-duplication and recovery, result persistence, history filtering, analytics, notifications and the scheduler.

GitHub Actions (`.github/workflows/ci.yml`) runs Ruff, Pytest, the Alembic migrations against PostgreSQL, the frontend typecheck / tests / build, and a Docker image build on every push and pull request.

## Troubleshooting

| Problem | Fix |
|---|---|
| Backend exits in production mode | `SECRET_KEY` must be set and at least 32 characters |
| `migrate` service fails | `docker compose logs migrate`; credentials in `.env` must match the existing volume — `docker compose down -v` resets local data |
| Checks never run | Make sure `worker` and `beat` are up (`docker compose ps`) and Redis is healthy |
| “URL points to a private or non-public IP” | That is SSRF protection working; set `ALLOW_PRIVATE_TARGETS=true` only if you really mean to monitor internal hosts |
| No emails arrive | Check **Settings → Recent notifications**: `skipped` = SMTP not configured, `failed` = error from the SMTP server |
| Port already in use | Change the host port in `docker-compose.yml` (e.g. `"8081:80"`) |

## Roadmap

Webhook / Slack / Telegram alerts · public status pages · response-body assertions · multi-region checks · teams and roles · TimescaleDB or partitioned `check_results` · Prometheus metrics · OpenTelemetry tracing.

## License

Released under the [MIT License](LICENSE).
