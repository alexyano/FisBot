$ErrorActionPreference = "Stop"

# repo root = parent of /scripts
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

# Prefer Windows Python launcher
$py = Get-Command py -ErrorAction SilentlyContinue
if (-not $py) {
  throw "Python launcher 'py' not found. Install Python from python.org and ensure 'py' is available."
}

# Create venv (Windows layout: .venv\Scripts\python.exe)
if (-not (Test-Path ".\.venv\Scripts\python.exe")) {
  py -3 -m venv .venv
}

# Activate venv
. .\.venv\Scripts\Activate.ps1

# Install deps
python -m pip install --upgrade pip
pip install -r requirements.txt

# Run
python -m drone_gui.main
