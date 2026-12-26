# DevConnect Release Verification Report

**Verification date:** 2026-12-26  
**Project:** Existing React/Vite frontend with FastAPI, SQLAlchemy, SQLite/Alembic backend  
**Result:** Local-development release checks passed. SMTP delivery and live PostgreSQL were not tested.

## Audit and changes

The existing application, API routes, SQLAlchemy models, migrations, tests, frontend, setup docs, and PowerShell scripts were reviewed. This project folder has no Git metadata, so a Git diff was unavailable; prior verification notes and the current source files were reviewed directly.

Targeted release changes:

- Added backend tests for invalid bearer tokens, expired OTP consumption, OTP attempt exhaustion, and the authentication-request rate limit.
- Updated `scripts/start.ps1` to preflight ports, accept alternate backend/frontend ports and an optional Vite API URL, and poll the loopback frontend endpoint reliably.
- Documented alternate-port startup in the Windows setup guides.
- Preserved the existing React UI and confirmation prompts for deletion.

## Exact verification commands and results

### Backend

From `backend`:

```powershell
python -m compileall -q app migrations tests
python -m pytest -q
```

- Compilation: **PASSED**.
- Pytest: **10 passed**, one third-party Starlette/AnyIO deprecation warning.

### Database

From `backend`, the complete verification script ran:

```powershell
python -m alembic upgrade head
python -m alembic current
python -m alembic heads
```

All passed; current and heads reported `0001_initial_schema (head)`.

A separate fresh temporary SQLite database was then migrated and inspected:

```powershell
$env:DATABASE_URL = "sqlite:///./devconnect_final_fresh_check.db"
python -m alembic upgrade head
python -m alembic current
python -m alembic heads
```

All passed on the newly created database. The temporary database and SQLite sidecar files were removed after the check.

### Frontend

From `frontend`, `scripts/verify.ps1` executed:

```powershell
npm install --no-audit --no-fund
npm run build
```

- Dependency install: **PASSED** (up to date).
- Vite production build: **PASSED**, Vite 6.0.7.

### Windows scripts and startup

- `scripts/verify.ps1`: **EXECUTED**, exit code 0; the full backend, migration, and frontend verification completed successfully.
- `scripts/start.ps1` and `scripts/verify.ps1`: PowerShell parser reported **no syntax errors**.
- The default ports were already occupied: port 5173 was Vite (PID 26084); port 8000 responded to the API health check (listener PID 24700, process details unavailable). Neither service was stopped.
- An initial alternate-port start attempt exposed a frontend readiness timeout. The probe was corrected to use `127.0.0.1` with a longer request timeout.
- The corrected startup script was **EXECUTED successfully**:

```powershell
$env:CORS_ORIGINS = "http://127.0.0.1:5176,http://localhost:5176"
.\scripts\start.ps1 -BackendPort 8002 -FrontendPort 5176 -ViteApiUrl "http://127.0.0.1:8002/api"
```

API health and frontend returned HTTP 200. Browser registration, local OTP verification, sign-in, and dashboard loading through these services passed with no captured JavaScript errors or failed API requests.

### Browser workflow

Browser automation exercised registration, local email verification, OTP login, project creation/editing/deletion, task creation/editing, task status and priority changes, due dates, dashboard statistics, logout/login, and persistence after an API restart and a fresh login. The project and edited task persisted across restart and sign-in. At 390px viewport width, the document had no horizontal overflow.

Native delete confirmation dialogs were accepted by the browser test; the application confirmation prompts were not removed or weakened. The API logged both delete requests as HTTP 204, SQLite showed no remaining projects or tasks for the test account, and the dashboard showed zero project/task counts after returning to Overview.

The browser harness emitted `ERR_ABORTED` request-failure events for those deletes despite the API's 204 logs and committed deletions. A test assertion also initially checked dashboard cards after the application navigated to its Projects page; the check was corrected by navigating to Overview, where zero counts passed. These were harness/assertion issues, not failed deletion operations.

## Security checks

- Argon2id password hashing and distinct salts: covered by passing tests.
- Valid OTP login and access-token use: passed; the authenticated `/api/auth/me` request succeeded.
- Missing and malformed bearer tokens: **401** responses verified.
- OTP expiry and one-time use: expired OTPs are consumed; replayed OTP use is rejected.
- OTP attempt limit: five failed attempts consume the OTP; subsequent use is rejected.
- Authentication request rate limiting: three requests were accepted and the next was **429**.
- Cross-user project and task updates/deletions: rejected by the passing ownership-isolation test.
- Development OTP access remains loopback/development-only; production route behavior is covered by tests. No real secrets are included in `.env.example` or the release archive.
- CORS was tested using an explicitly configured origin for the alternate-port browser startup.

## Not tested / limitations

- SMTP delivery: **NOT TESTED**; SMTP credentials were unavailable.
- Live PostgreSQL connection and migration: **NOT TESTED**; no PostgreSQL service was available. SQLite and the `DATABASE_URL` configuration were verified.
- Frontend lint and unit tests: **NOT RUN**; no corresponding scripts are configured in `package.json`.
- The default-port startup was not launched because its ports were occupied; the same startup script was run successfully on free alternate ports.
- The local app is still an MVP: JWTs are stored in localStorage, and multi-instance production rate limiting, account recovery, and team collaboration are outside the current scope.
- After startup verification, Windows continued to report API listeners on test ports 8001/8002 as healthy, but their reported PIDs were no longer available through `Get-Process`/CIM for targeted cleanup. The Vite test ports were free, default services were left untouched, and the test-created account/OTP/project/task data was removed.

## Release archive

`DevConnect_RELEASE.zip` was integrity-checked and inspected. It includes the source, frontend, backend, tests, migrations, README, `START_HERE.md`, PowerShell scripts, `.env.example` files, and this report. It excludes `.env`, databases, virtual environments, `node_modules`, build output, Python caches, logs, and temporary files.
