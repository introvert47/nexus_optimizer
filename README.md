# Nexus Optimizer v2.5

A safe, reversible Windows gaming & system optimizer with a modern dark Python UI (**Canvas ring gauges**, **live CPU/RAM sparkline chart**, **Process Manager**, and zero PyQt/Electron bloat).

Unlike typical "one-click optimizers" that permanently alter priorities, wipe useful caches like Prefetch, or break Windows services, **Nexus Optimizer v2.5** snapshots every change and **automatically restores your original power plan and process priorities** when your game closes or when you exit.

---

## One-Line Launch (PowerShell as Administrator)

```powershell
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; irm "https://raw.githubusercontent.com/introvert47/nexus_optimizer/main/run.ps1" | iex
```

*(Requires Python 3.9+ installed on Windows. The launcher checks for `psutil`, installs it if missing, and starts the GUI.)*

---

## What's New in v2.5

- **Upgraded Modern Dashboard UI:** Custom Canvas circular **Ring Gauges** for CPU, RAM, System Drive, and **Health Score (0–100)**, plus a rolling **Live CPU & RAM Sparkline Chart**, bottom status bar (uptime, active processes, rollback count), and **Accent Theme Switcher** (**Violet**, **Cyan**, **Emerald**, **Amber**).
- **Live Process Manager Tab:** Search and sort active processes by **RAM** or **CPU**, then safely **Boost (High)**, **Lower (Below Normal)**, **Trim Working Set**, or **End Task** (with strict protection for Windows system-critical processes).
- **Gaming Readiness Check:** One-click check of Admin status, active power plan, available RAM, free disk space, reclaimable temp junk, and Health Score.
- **Export Diagnostic Report:** Save a clean `.txt` or `.json` snapshot of your system metrics, active power plan, rollback items, and activity log.
- **Game Booster (With Automatic Rollback):** Editable Game Watchlist (`.exe` browser) and Soft-Throttle list. Safely elevates games to **High** (never **Realtime**), softly lowers background apps to **Below Normal**, switches to **Ultimate / High Performance** power plan, trims idle RAM, and **auto-restores everything on exit**.
- **Smart Cleaner (Dry-Run First):** Scans first and shows exact file counts & reclaimable **MB/GB** before deleting. Prefetch cleanup is optional and **OFF by default** because Windows uses it to speed up app launches.
- **Startup & Network:** Read-only Windows Startup entry inspector and one-click **Flush DNS**.
- **Non-Blocking Diagnostics:** Streams live output from `SFC /scannow`, `DISM /RestoreHealth`, and read-only `CHKDSK C:` with a **Cancel** button.

---

## Local Run

```bash
pip install -r requirements.txt
python -m nexus_optimizer.main
```

For lightweight terminal mode:

```bash
python -m nexus_optimizer.main --cli
```

---

## How to Upload to GitHub

1. Extract the contents of `nexus_optimizer_v2.5.zip` directly into your local repo folder so `nexus_optimizer/`, `run.ps1`, `requirements.txt`, and `README.md` sit at the root of the repository.
2. Open a terminal inside that folder and run:

```bash
git init
git add .
git commit -m "Upgrade to Nexus Optimizer v2.5"
git branch -M main
git remote add origin https://github.com/introvert47/nexus_optimizer.git
git push -u origin main --force
```

*(If you already cloned your repo, skip `git init` and `git remote add origin`, and just run `git add .`, `git commit -m "Upgrade to Nexus Optimizer v2.5"`, and `git push`.)*

---

## Optional: Build Standalone `.exe`

```bash
pip install pyinstaller
python -c "open('launch.py','w').write('from nexus_optimizer.main import main\nmain()\n')"
pyinstaller --noconfirm --onefile --windowed --name NexusOptimizer launch.py
```

---

## Bugs Fixed From v1

1. **`proc.set_priority()` crash:** Replaced nonexistent `psutil` method with proper Windows `SetPriorityClass` / `psutil.nice()`.
2. **Unused managers:** Wired `PowerManager`, `MemoryManager`, and `SchedulerManager` directly into `OptimizationEngine`.
3. **`PowerGetActiveScheme` memory bug:** Fixed wrong `LPWSTR` signature to `POINTER(GUID)` with proper `kernel32.LocalFree()` cleanup.
4. **No rollback:** Added full PID priority and power-plan snapshots with automatic restoration.
5. **PyInstaller `-c` breakage:** Replaced detached `sys.executable -c` hack with a clean in-process daemon thread.
6. **`SafeHandle` check bug:** Fixed `wintypes.HANDLE(-1)` comparison against Python `int -1`.
7. **Blind Prefetch wiping & missing space preview:** Added dry-run byte scanning and moved Prefetch to opt-in (off by default).
