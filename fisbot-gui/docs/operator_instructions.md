# Operator instructions (Phase 0)

## Run (Windows dev)
PowerShell in repo root:
- `.\scriptsun_dev.ps1`

Expected:
- Window opens
- Event Log shows startup entries based on config

## Build exe (Windows)
- `.\scriptsuild_windows.ps1`

Expected:
- `dist\fisbot-gui\fisbot-gui.exe` (or similar PyInstaller output)

Phase 0 does not yet implement video/network/control.
