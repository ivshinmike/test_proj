$ErrorActionPreference = "Stop"

if (-not (Test-Path "backend")) {
    throw "Folder 'backend' was not found."
}

if (-not (Test-Path "venv")) {
    throw "Virtual environment 'venv' was not found. Run .\setup_backend.ps1 first."
}

Push-Location "backend"
try {
    ..\venv\Scripts\python bot_main.py
}
finally {
    Pop-Location
}
