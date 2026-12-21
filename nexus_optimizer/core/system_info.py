"""
system_info.py — Live health score, bottleneck hints, and safe process listing.
"""

import time
from nexus_optimizer.core.bindings import IS_WINDOWS

try:
    import psutil
except ImportError:
    psutil = None


def get_uptime_str() -> str:
    if not psutil:
        return "—"
    try:
        secs = int(time.time() - psutil.boot_time())
        hrs, rem = divmod(max(0, secs), 3600)
        mins = rem // 60
        if hrs >= 24:
            days, hrs = divmod(hrs, 24)
            return f"{days}d {hrs}h {mins}m"
        return f"{hrs}h {mins}m"
    except Exception:
        return "—"


def get_system_snapshot() -> dict:
    snap = {
        "cpu": 0.0,
        "ram": 0.0,
        "ram_used_gb": 0.0,
        "ram_total_gb": 0.0,
        "disk": 0.0,
        "disk_free_gb": 0.0,
        "procs": 0,
        "uptime": "—",
        "health": 100,
        "tip": "Install psutil for live telemetry.",
    }
    if not psutil:
        return snap

    try:
        cpu = float(psutil.cpu_percent(interval=None))
        vm = psutil.virtual_memory()
        disk_root = "C:\\" if IS_WINDOWS else "/"
        dk = psutil.disk_usage(disk_root)
        proc_count = len(psutil.pids())

        snap.update({
            "cpu": cpu,
            "ram": float(vm.percent),
            "ram_used_gb": vm.used / (1024 ** 3),
            "ram_total_gb": vm.total / (1024 ** 3),
            "disk": float(dk.percent),
            "disk_free_gb": dk.free / (1024 ** 3),
            "procs": proc_count,
            "uptime": get_uptime_str(),
        })

        # Compute transparent health score (0-100)
        score = 100
        tips = []
        if vm.percent > 85:
            score -= 28
            tips.append("High RAM usage — try Trim RAM or close browser tabs.")
        elif vm.percent > 70:
            score -= 12
            tips.append("Moderate RAM usage.")
        if cpu > 85:
            score -= 25
            tips.append("High CPU load detected — check Processes tab.")
        elif cpu > 60:
            score -= 10
        if dk.percent > 92:
            score -= 22
            tips.append("System drive nearly full — run Smart Cleaner.")
        elif dk.percent > 80:
            score -= 8
        if proc_count > 260:
            score -= 6

        snap["health"] = max(10, min(100, score))
        snap["tip"] = tips[0] if tips else "System looks healthy and ready to play."
    except Exception:
        pass
    return snap


def list_top_processes(search: str = "", sort_by: str = "ram", limit: int = 80) -> list[dict]:
    """Returns active processes sorted by RAM MB or CPU %, filtered by optional search."""
    if not psutil:
        return []
    q = search.strip().lower()
    rows = []
    for proc in psutil.process_iter(["pid", "name", "memory_info", "cpu_percent"]):
        try:
            info = proc.info
            name = info.get("name") or ""
            if q and q not in name.lower():
                continue
            mem = info.get("memory_info")
            ram_mb = (mem.rss / (1024 ** 2)) if mem else 0.0
            cpu_pct = float(info.get("cpu_percent") or 0.0)
            rows.append({
                "pid": int(info["pid"]),
                "name": name,
                "ram_mb": round(ram_mb, 1),
                "cpu": round(cpu_pct, 1),
            })
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue

    key = (lambda r: r["cpu"]) if sort_by == "cpu" else (lambda r: r["ram_mb"])
    rows.sort(key=key, reverse=True)
    return rows[:limit]
