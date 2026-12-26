param(
  [ValidateRange(1, 65535)]
  [int]$BackendPort = 8000,
  [ValidateRange(1, 65535)]
  [int]$FrontendPort = 5173,
  [string]$ViteApiUrl
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root 'backend'
$Frontend = Join-Path $Root 'frontend'
$Python = Join-Path $Backend '.venv\Scripts\python.exe'
$ApiUrl = "http://127.0.0.1:$BackendPort"
$FrontendUrl = "http://127.0.0.1:$FrontendPort"

if ($BackendPort -eq $FrontendPort) {
  throw 'BackendPort and FrontendPort must be different.'
}
foreach ($port in @($BackendPort, $FrontendPort)) {
  if (Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue) {
    throw "Port $port is already in use. Choose another port or stop the service that owns it."
  }
}

if (-not (Test-Path (Join-Path $Backend '.env'))) {
  throw 'backend/.env is missing. Copy backend/.env.example and set SECRET_KEY and OTP_PEPPER first.'
}
if (-not (Test-Path $Python)) {
  throw 'Backend virtual environment is missing. Run scripts/verify.ps1 first.'
}
if (-not (Test-Path (Join-Path $Frontend 'node_modules'))) {
  throw 'Frontend dependencies are missing. Run scripts/verify.ps1 first.'
}

Push-Location $Backend
try {
  & $Python -m alembic upgrade head
  if ($LASTEXITCODE -ne 0) { throw 'Database migration failed; services were not started.' }
} finally { Pop-Location }

$BackendProcess = Start-Process `
  -FilePath $Python `
  -ArgumentList @('-m', 'uvicorn', 'app.main:app', '--reload', '--port', "$BackendPort") `
  -WorkingDirectory $Backend `
  -PassThru

$ApiReady = $false
$ApiError = $null
for ($attempt = 0; $attempt -lt 40; $attempt++) {
  if ($BackendProcess.HasExited) { throw 'Backend process exited before becoming ready.' }
  try {
    $Health = Invoke-RestMethod -Uri "$ApiUrl/api/health" -TimeoutSec 2
    if ($Health.status -eq 'ok') { $ApiReady = $true; break }
  } catch { $ApiError = $_.Exception.Message }
  Start-Sleep -Milliseconds 500
}
if (-not $ApiReady) { throw "Backend did not become ready at $ApiUrl. $ApiError" }

$CommandProcessor = Join-Path $env:SystemRoot 'System32\cmd.exe'
$PreviousViteApiUrl = $env:VITE_API_URL
if ($ViteApiUrl) { $env:VITE_API_URL = $ViteApiUrl }
try {
  $FrontendCommand = "npm run dev -- --port $FrontendPort --strictPort"
  $FrontendProcess = Start-Process `
    -FilePath $CommandProcessor `
    -ArgumentList @('/c', $FrontendCommand) `
    -WorkingDirectory $Frontend `
    -PassThru
} finally {
  if ($null -eq $PreviousViteApiUrl) {
    Remove-Item Env:VITE_API_URL -ErrorAction SilentlyContinue
  } else {
    $env:VITE_API_URL = $PreviousViteApiUrl
  }
}

$FrontendReady = $false
$FrontendError = $null
for ($attempt = 0; $attempt -lt 40; $attempt++) {
  if ($FrontendProcess.HasExited) { throw 'Frontend process exited before becoming ready.' }
  try {
    $null = Invoke-WebRequest -Uri "$FrontendUrl/" -UseBasicParsing -TimeoutSec 5
    $FrontendReady = $true
    break
  } catch { $FrontendError = $_.Exception.Message }
  Start-Sleep -Milliseconds 500
}
if (-not $FrontendReady) { throw "Frontend did not become ready at $FrontendUrl. $FrontendError" }

Write-Host "Backend process: $($BackendProcess.Id) ($ApiUrl)" -ForegroundColor Green
Write-Host "Frontend process: $($FrontendProcess.Id) ($FrontendUrl)" -ForegroundColor Green
Write-Host 'Close the two service windows or stop their process IDs to shut DevConnect down.'
