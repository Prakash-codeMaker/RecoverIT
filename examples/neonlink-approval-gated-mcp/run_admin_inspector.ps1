$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { throw "uv is required. Run .\setup_windows.ps1 first." }
if (-not (Get-Command npx -ErrorAction SilentlyContinue)) { throw "Node.js/npm (npx) is required for MCP Inspector. Install Node.js LTS, reopen PowerShell, then retry." }
$env:DEMO_DB_PATH = Join-Path $PSScriptRoot 'approval-gated-demo-v2.sqlite3'
$env:DEMO_ACTOR = 'admin-01'
$env:DEMO_ROLE = 'admin'
Write-Host "Starting ADMIN MCP Inspector. Keep this window open." -ForegroundColor Cyan
uv run mcp dev server.py
