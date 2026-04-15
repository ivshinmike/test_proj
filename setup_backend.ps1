$ErrorActionPreference = "Stop"

if (-not (Test-Path "backend")) {
    throw "Folder 'backend' was not found."
}

if (-not (Test-Path "venv")) {
    python -m venv venv
}

.\venv\Scripts\python -m pip install -r "requirements.txt"

Write-Host "Backend dependencies installed."
