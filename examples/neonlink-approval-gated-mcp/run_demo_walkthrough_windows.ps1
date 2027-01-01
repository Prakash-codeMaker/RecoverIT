$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { throw "uv is required. Run .\setup_windows.ps1 first." }
uv run python demo_walkthrough.py | Tee-Object -FilePath demo_output.txt
if ($LASTEXITCODE -ne 0) { throw "Walkthrough failed with exit code $LASTEXITCODE" }
Write-Host "Walkthrough complete. See demo_output.txt." -ForegroundColor Green
