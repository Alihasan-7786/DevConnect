$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root 'backend'
$Frontend = Join-Path $Root 'frontend'

Write-Host '== DevConnect verification ==' -ForegroundColor Cyan

if (-not (Test-Path (Join-Path $Backend '.env'))) {
  Copy-Item (Join-Path $Backend '.env.example') (Join-Path $Backend '.env')
  Write-Host 'Created backend/.env. Set unique SECRET_KEY and OTP_PEPPER values, then rerun.' -ForegroundColor Yellow
  throw 'Configure backend/.env before running verification.'
}

Push-Location $Backend
try {
  if (-not (Test-Path '.venv')) { python -m venv .venv }
  $Python = Join-Path $Backend '.venv\Scripts\python.exe'
  & $Python -m pip install -r requirements.txt
  if ($LASTEXITCODE -ne 0) { throw 'Backend dependency installation failed.' }
  & $Python -m compileall -q app migrations tests
  if ($LASTEXITCODE -ne 0) { throw 'Python compilation failed.' }
  & $Python -m pytest -q
  if ($LASTEXITCODE -ne 0) { throw 'Backend tests failed.' }
  & $Python -m alembic upgrade head
  if ($LASTEXITCODE -ne 0) { throw 'Alembic upgrade failed.' }
  & $Python -m alembic current
  if ($LASTEXITCODE -ne 0) { throw 'Alembic current failed.' }
  & $Python -m alembic heads
  if ($LASTEXITCODE -ne 0) { throw 'Alembic heads failed.' }
} finally { Pop-Location }

Push-Location $Frontend
try {
  npm install --no-audit --no-fund
  if ($LASTEXITCODE -ne 0) { throw 'Frontend dependency installation failed.' }
  npm run build
  if ($LASTEXITCODE -ne 0) { throw 'Frontend production build failed.' }
} finally { Pop-Location }

Write-Host 'All verification commands completed successfully.' -ForegroundColor Green
