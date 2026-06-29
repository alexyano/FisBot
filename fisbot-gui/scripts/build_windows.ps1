$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$py = Get-Command py -ErrorAction SilentlyContinue
if (-not $py) {
  throw "Python launcher 'py' not found. Install Python from python.org and ensure 'py' is available."
}

if (-not (Test-Path ".\.venv\Scripts\python.exe")) {
  py -3 -m venv .venv
}

. .\.venv\Scripts\Activate.ps1

python -m pip install --upgrade pip
pip install -r requirements.txt
pip install pyinstaller

if (Test-Path ".\build") { Remove-Item -Recurse -Force ".\build" }
if (Test-Path ".\dist")  { Remove-Item -Recurse -Force ".\dist"  }

pyinstaller `
  --name "fisbot-gui" `
  --noconsole `
  --icon ".\assets\icon.ico" `
  --add-data ".\config;config" `
  --add-data ".\assets;assets" `
  --paths ".\src" `
  ".\src\drone_gui\main.py"
