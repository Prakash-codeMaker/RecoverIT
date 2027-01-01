$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

Write-Host "RecoverIT Approval-Gated MCP Demo setup" -ForegroundColor Cyan

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    throw "uv is not installed. Install it from https://docs.astral.sh/uv/getting-started/installation/ and reopen PowerShell."
}
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    throw "Python 3.11+ is required. Install Python, reopen PowerShell and retry."
}
$pythonVersion = python --version 2>&1
Write-Host "Detected $pythonVersion"
if ($pythonVersion -notmatch 'Python 3\.(1[1-9]|[2-9][0-9])') {
    throw "Python 3.11 or newer is required; detected: $pythonVersion"
}

Write-Host "Installing the official MCP Python SDK and CLI..." -ForegroundColor Cyan
uv sync
if ($LASTEXITCODE -ne 0) { throw "uv sync failed with exit code $LASTEXITCODE" }

Write-Host "Running workflow and server-surface tests..." -ForegroundColor Cyan
uv run python -m unittest discover -v
if ($LASTEXITCODE -ne 0) { throw "Tests failed with exit code $LASTEXITCODE" }

Write-Host "Running the deterministic synthetic walkthrough..." -ForegroundColor Cyan
uv run python demo_walkthrough.py | Tee-Object -FilePath demo_output.txt
if ($LASTEXITCODE -ne 0) { throw "Walkthrough failed with exit code $LASTEXITCODE" }

Write-Host "Checking MCP CLI..." -ForegroundColor Cyan
uv run mcp --help | Out-Host
if ($LASTEXITCODE -ne 0) { throw "MCP CLI check failed with exit code $LASTEXITCODE" }

Write-Host "Setup complete. No external messages or payment actions were sent." -ForegroundColor Green
Write-Host "Next: run .\run_operator_inspector.ps1 and .\run_approver_inspector.ps1 in separate PowerShell windows."
