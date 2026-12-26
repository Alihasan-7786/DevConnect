# Start DevConnect on Windows

1. Install Python 3.11+ and Node.js 20+.
2. Open this folder in PowerShell.
3. Copy `backend/.env.example` to `backend/.env`.
4. Generate two different secrets with `py -c "import secrets; print(secrets.token_urlsafe(48))"` and set `SECRET_KEY` and `OTP_PEPPER` in `backend/.env`. Do not share or commit `.env`.
5. Leave `ENVIRONMENT=development` and SMTP unset for local OTP testing. The sign-up/sign-in screen provides a loopback-only **Use local development code** action; no email is claimed to have been sent.
6. Run `.\scripts\verify.ps1`. It creates an isolated Python environment if needed, installs dependencies, tests the backend, applies/checks Alembic migrations, installs frontend packages, and builds the frontend.
7. Run `.\scripts\start.ps1` to migrate and start the API and frontend in separate processes on ports 8000 and 5173. The script checks those ports before launch.
8. Open `http://localhost:5173`; API docs are at `http://127.0.0.1:8000/docs`.

See `VERIFICATION_REPORT.md` for exact current test results and known limitations.

If the default ports are occupied, choose free ports and configure the frontend origin/API URL, for example:

```powershell
$env:CORS_ORIGINS = "http://localhost:5175,http://127.0.0.1:5175"
.\scripts\start.ps1 -BackendPort 8001 -FrontendPort 5175 -ViteApiUrl "http://127.0.0.1:8001/api"
```

For SMTP delivery, configure `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, and `SMTP_FROM`. Use a provider app password. Keep those credentials only in `backend/.env` or a production secret manager.

If the frontend API is hosted elsewhere, copy `frontend/.env.example` to `frontend/.env` and set `VITE_API_URL` to the backend API URL ending in `/api`.
