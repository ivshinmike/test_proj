$ErrorActionPreference = "Stop"

if (-not (Test-Path "venv")) {
    throw "Virtual environment 'venv' was not found. Run .\setup_backend.ps1 first."
}

.\venv\Scripts\python -m unittest discover -s "tests" -v
