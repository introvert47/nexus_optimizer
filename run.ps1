# Nexus Optimizer v2.5 — One-Line Safe Launcher
$ErrorActionPreference = "Stop"

Write-Host "======================================" -ForegroundColor Cyan
Write-Host "       NEXUS OPTIMIZER v2.5           " -ForegroundColor Cyan
Write-Host "======================================" -ForegroundColor Cyan

# Check Admin privileges
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) {
    Write-Host "[!] Re-launching as Administrator..." -ForegroundColor Yellow
    $cmd = "[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; & ([scriptblock]::Create((irm 'https://raw.githubusercontent.com/introvert47/nexus_optimizer/main/run.ps1')))"
    Start-Process powershell -Verb RunAs -ArgumentList "-ExecutionPolicy Bypass -NoProfile -Command `"$cmd`""
    exit
}

# Verify Python 3 is installed
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Host "[X] Python 3 is required. Install it from https://www.python.org/downloads/" -ForegroundColor Red
    pause
    exit 1
}

# Download latest repo archive into temp folder and run directly
$dest = Join-Path $env:TEMP "nexus_optimizer_app"
$zipPath = Join-Path $env:TEMP "nexus_optimizer.zip"
$url = "https://github.com/introvert47/nexus_optimizer/archive/refs/heads/main.zip"

Write-Host "[*] Downloading latest Nexus Optimizer..." -ForegroundColor Cyan
if (Test-Path $dest) { Remove-Item $dest -Recurse -Force }
Invoke-WebRequest -Uri $url -OutFile $zipPath -UseBasicParsing
Expand-Archive -Path $zipPath -DestinationPath $dest -Force
Remove-Item $zipPath -Force -ErrorAction SilentlyContinue

$appDir = Get-ChildItem -Path $dest -Directory | Select-Object -First 1
if (-not $appDir) {
    Write-Host "[X] Extraction failed." -ForegroundColor Red
    exit 1
}

Set-Location $appDir.FullName

# Ensure psutil is installed
python -c "import psutil" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "[*] Installing psutil..." -ForegroundColor Cyan
    python -m pip install -r requirements.txt
}

Write-Host "[+] Launching Nexus Optimizer v2.5..." -ForegroundColor Green
python -m nexus_optimizer.main
