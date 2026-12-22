# Nexus Optimizer v2.5

A safe, reversible Windows gaming and system optimizer with a modern dark Python UI.

Unlike typical optimizers that permanently change priorities or break Windows services, **Nexus Optimizer** snapshots every tweak and **automatically restores your original power plan and process priorities** when your game closes or when you exit.

---

## Quick Launch (No Install Needed)

1. Press the **Windows Key**, type **PowerShell**.
2. Right-click **Windows PowerShell** → **Run as Administrator**.
3. Copy and paste this command, then press **Enter**:

```powershell
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; irm "https://raw.githubusercontent.com/introvert47/nexus_optimizer/main/run.ps1" | iex
```

*(Requires **Python 3.9+** on Windows. The script automatically downloads the latest version, installs `psutil` if needed, and opens the app.)*

---

## Features

* **Dashboard:** Live circular gauges for **CPU**, **RAM**, **System Drive**, and **Health Score (0–100)**, rolling **CPU & RAM sparkline graph**, uptime & process counter, **Readiness Check**, and **Export Report** (`.txt` / `.json`).
* **Game Booster (Auto-Rollback):** Add any game `.exe` to the watchlist. When launched, Nexus safely elevates it to **High** priority, softly lowers background apps to **Below Normal** (safe for Discord/voice chat), switches to **Ultimate / High Performance** power plan, and trims idle RAM — then **restores everything automatically** when you close the game.
* **Process Manager:** Search and sort active processes by **RAM** or **CPU**. Boost, lower priority, trim working set, or end tasks safely (system-critical Windows processes are protected).
* **Smart Cleaner (Dry-Run First):** Scans first and shows exact file counts and reclaimable space before deleting anything. Prefetch cleanup is optional and **OFF by default**.
* **Startup & Network:** Inspect Windows Startup apps (Registry & Startup Folder) and flush your DNS cache in one click.
* **Diagnostics:** Run **SFC `/scannow`**, **DISM `/RestoreHealth`**, and read-only **CHKDSK `C:`** with live streaming output and a **Cancel** button.
* **Themes:** Switch between **Violet**, **Cyan**, **Emerald**, and **Amber** accent colors in Settings.

---

## Requirements

* Windows 10 or Windows 11
* Python 3.9+ (added to `PATH`)
* Administrator privileges (for power-plan switching, priority boosting, and system scans)
