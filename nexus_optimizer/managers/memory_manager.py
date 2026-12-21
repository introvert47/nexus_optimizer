"""
memory_manager.py — Safe RAM working-set trimming and standby list purge.
Measures actual memory freed instead of blindly claiming success.
"""

import ctypes
from nexus_optimizer.core.bindings import IS_WINDOWS, kernel32, ntdll, psapi
from nexus_optimizer.core.handles import SafeHandle
from nexus_optimizer.core.privileges import enable_privilege

SystemMemoryListInformation = 0x50
MemoryPurgeStandbyList = 0x2
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
PROCESS_SET_QUOTA = 0x0100

SYSTEM_CRITICAL = {
    "system", "registry", "smss.exe", "csrss.exe", "wininit.exe",
    "services.exe", "lsass.exe", "svchost.exe", "dwm.exe",
}

try:
    import psutil
except ImportError:
    psutil = None


class MemoryManager:
    def __init__(self):
        if IS_WINDOWS:
            enable_privilege("SeIncreaseQuotaPrivilege")

    def get_ram_usage(self) -> dict:
        if psutil:
            vm = psutil.virtual_memory()
            return {
                "percent": vm.percent,
                "used_gb": vm.used / (1024 ** 3),
                "total_gb": vm.total / (1024 ** 3),
                "avail_mb": vm.available / (1024 ** 2),
            }
        return {"percent": 0.0, "used_gb": 0.0, "total_gb": 0.0, "avail_mb": 0.0}

    def empty_process_working_set(self, pid: int) -> bool:
        if not IS_WINDOWS or not kernel32 or not psapi:
            return False
        h_proc = kernel32.OpenProcess(
            PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_SET_QUOTA, False, pid
        )
        if not h_proc:
            return False
        with SafeHandle(h_proc) as handle:
            return bool(psapi.EmptyWorkingSet(handle))

    def clear_system_standby_list(self) -> bool:
        if not IS_WINDOWS or not ntdll:
            return False
        if not enable_privilege("SeProfileSingleProcessPrivilege"):
            enable_privilege("SeDebugPrivilege")
        from ctypes import wintypes
        command = wintypes.ULONG(MemoryPurgeStandbyList)
        status = ntdll.NtSetSystemInformation(
            SystemMemoryListInformation,
            ctypes.byref(command),
            ctypes.sizeof(command),
        )
        return status == 0

    def smart_trim(self, exclude_names: set[str] | None = None) -> dict:
        """
        Trims idle working sets for non-critical processes and optionally purges
        the Windows standby list. Returns how many processes were trimmed and MB freed.
        """
        if not IS_WINDOWS:
            return {"trimmed": 0, "standby_purged": False, "freed_mb": 0.0, "note": "Windows only"}

        before = self.get_ram_usage()["avail_mb"]
        exclude = {n.lower() for n in (exclude_names or set())} | SYSTEM_CRITICAL
        trimmed = 0

        if psutil:
            for proc in psutil.process_iter(["pid", "name"]):
                try:
                    name = (proc.info["name"] or "").lower()
                    if not name or name in exclude:
                        continue
                    if self.empty_process_working_set(proc.info["pid"]):
                        trimmed += 1
                except Exception:
                    continue

        standby = self.clear_system_standby_list()
        after = self.get_ram_usage()["avail_mb"]
        freed_mb = max(0.0, after - before)
        return {
            "trimmed": trimmed,
            "standby_purged": standby,
            "freed_mb": round(freed_mb, 1),
            "note": "OK",
        }
