<img width="1917" height="922" alt="image" src="https://github.com/user-attachments/assets/9d6d2e40-0f87-4eee-ac9a-1d86ea2f3b3b" />
<img width="1917" height="920" alt="image" src="https://github.com/user-attachments/assets/d082b6ba-00d4-4a8f-bebb-2a31511c3527" />
<img width="1892" height="927" alt="image" src="https://github.com/user-attachments/assets/d0351f4a-aadb-4e85-ba3e-0b4d83bd3f15" />
<img width="1917" height="928" alt="image" src="https://github.com/user-attachments/assets/1a25b689-7f92-4e38-be62-662e668cf0ed" />
<img width="1917" height="923" alt="image" src="https://github.com/user-attachments/assets/425be85a-b1b9-45ec-805c-3a53545fb4a8" />




# DevConnect

DevConnect is a responsive, single-user project and task workspace built with React, FastAPI and SQLAlchemy. It provides private projects, task tracking, priorities, due dates and a dashboard. It is a portfolio MVP, not yet a production-hardened SaaS product.

## Features

- Email-verified account registration.
- Email OTP sign-in (six digits, five-minute expiry, single use, attempt limit and resend cooldown).
- Argon2id password hashing with a fresh random salt per password (managed by `pwdlib`).
- Short-lived JWT access tokens.
- Owner-scoped project and task create, read, update, and delete operations.
- Project status and task status/priority editing, due dates, and dashboard progress statistics.
- Dashboard metrics, project progress and task status.
- PostgreSQL support and SQLite for local development.
- OpenAPI / Swagger documentation at `/docs`.

## Requirements

- Python 3.11+
- Node.js 20+
- PostgreSQL (optional for local development; SQLite is the default)
- SMTP account only if OTPs should be delivered by email

## Backend setup (Windows PowerShell)

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `backend/.env`. Generate independent secrets:

```powershell
py -c "import secrets; print(secrets.token_urlsafe(48))"
```

Use one generated value for `SECRET_KEY`, and generate a different value for `OTP_PEPPER`. Never commit `.env`. The example sets `ENVIRONMENT=development` and leaves SMTP disabled. The UI offers a local-code helper after requesting a verification or sign-in code; it only works from loopback clients in development and does not claim that email was sent. For real delivery, uncomment and configure SMTP settings with an app password.

For SQLite, keep `DATABASE_URL=sqlite:///./devconnect.db`. For PostgreSQL, use a URL such as:

`postgresql+psycopg://username:password@localhost:5432/devconnect`

Apply database migrations and start the API:

```powershell
alembic upgrade head
uvicorn app.main:app --reload
```

API: http://127.0.0.1:8000
Swagger: http://127.0.0.1:8000/docs

## Frontend setup

In another terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. For a deployed backend, set `VITE_API_URL` to the backend API base URL (including `/api`) before building.

After setup, start both services in separate processes from the project root:

```powershell
.\scripts\start.ps1
```

The script checks its ports before launch and supports alternate ports. When using a non-default frontend port, allow that origin in `backend/.env` and pass the backend API URL to Vite:

```powershell
$env:CORS_ORIGINS = "http://localhost:5175,http://127.0.0.1:5175"
.\scripts\start.ps1 -BackendPort 8001 -FrontendPort 5175 -ViteApiUrl "http://127.0.0.1:8001/api"
```

## Authentication flow

1. Register with name, email and a password of at least 10 characters.
2. Verify the address using a real SMTP email or the loopback-only local development code helper.
3. Sign in by requesting and verifying a fresh OTP.
4. The API returns a 30-minute JWT access token.

OTP values are never included in registration or OTP-request responses and are stored as keyed hashes. Unknown email addresses receive the same outward request response to reduce account enumeration. Both `SECRET_KEY` and `OTP_PEPPER` are mandatory, independent secrets (at least 32 characters); the application intentionally refuses to start if either is missing or too short. Requests are subject to per-code resend and verification-attempt limits; production deployment should additionally use a shared rate limiter (for example Redis) and monitoring to enforce limits across multiple app instances.

## Tests

```powershell
cd backend
python -m pytest -q
```

The included tests cover health, Argon2 password hashing/salts, local OTP verification, protected-route behavior, CRUD and cross-user project/task ownership. Run them from the backend folder against `test_devconnect.db`.

The complete verification script runs Python compilation, pytest, Alembic upgrade/current/heads, `npm install`, and the frontend production build:

```powershell
.\scripts\verify.ps1
```

See [VERIFICATION_REPORT.md](./VERIFICATION_REPORT.md) for the latest release audit, exact results, and limitations.

## Security and deployment notes

- Set `ENVIRONMENT=production`, a unique `SECRET_KEY` of at least 32 characters, a separate `OTP_PEPPER`, strict `CORS_ORIGINS`, and SMTP secrets in the hosting provider's secret manager.
- Use HTTPS. The frontend currently stores the short-lived bearer token in `localStorage`; this is convenient for the portfolio MVP but increases impact if an XSS bug occurs. Before production, move authentication to secure, HttpOnly, SameSite cookies and add CSRF protection, or adopt a carefully reviewed BFF pattern.
- Add Redis-backed IP/email rate limits, email delivery monitoring, password reset/account recovery, refresh-token rotation, audit logging, security headers, backups and operational alerts before public production use.
- Alembic migration `0001_initial_schema` is designed to create a fresh schema and add the email verification field to the earlier MVP's users table. Back up any existing database before migrating. Existing PBKDF2 password hashes cannot be converted to Argon2id without the original passwords; OTP login does not rely on those hashes. New registrations use Argon2id.
- This version remains a single-user workspace MVP. Team invitations, shared workspaces, task assignment, comments, file uploads, notifications and a native mobile app are not implemented.

## Project structure

```text
devconnect/
  backend/
    app/main.py
    migrations/
    tests/
    requirements.txt
    .env.example
  frontend/
    src/main.jsx
    src/style.css
    package.json
    index.html
  README.md
```

## Existing database upgrade

Back up `backend/devconnect.db` first. Run `alembic upgrade head` from the backend directory. Accounts created by the older MVP are marked unverified by the migration and must complete email verification once; the login flow will request that verification code. Do not delete the old database unless you intentionally want to discard existing workspace data.


## Verification scope

Run `scripts/verify.ps1` on Windows with Python 3.11+ and Node.js 20+ plus internet access to install dependencies. The script compiles Python, runs pytest, applies and inspects Alembic migrations, and builds the Vite frontend. A successful local run is required before describing this copy as fully verified.

## Local development OTP behavior

When SMTP is unset and `ENVIRONMENT=development`, OTP values remain in process memory for at most five minutes and are retrievable only by loopback clients through the local UI helper (`GET /api/auth/dev/otp`). Codes are never written to logs or returned by registration/OTP-request responses. The helper returns 404 outside development or for non-loopback clients. Production must set `ENVIRONMENT=production` and configure SMTP; without SMTP, OTP requests fail with HTTP 503 rather than claiming delivery.

