# run_as_admin.ps1 — Auto-elevating wrapper for Local QA Agent desktop probe
# Usage: .\run_as_admin.ps1 [additional args passed to desktop_probe.py]
# Example: .\run_as_admin.ps1 --goal "start play" --target "Play" --execute --max-steps 5

param([string]$AdditionalArgs = "")

# Check if running as Administrator
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)

if (-not $isAdmin) {
    Write-Host "Not running as Administrator. Re-launching elevated..." -ForegroundColor Yellow
    $arguments = "-File `"$PSCommandPath`" $AdditionalArgs"
    Start-Process powershell.exe -Verb RunAs -ArgumentList $arguments
    exit
}

Write-Host "Running as Administrator" -ForegroundColor Green

# Set PATH to include git (needed for version info)
$env:PATH += ";C:\Program Files\Git\bin;C:\Program Files\Git\usr\bin"

# Run the desktop probe
cd "D:\projects\project_1089"
.\venv\Scripts\python.exe .\desktop_probe.py $AdditionalArgs