"""
scheduler_manager.py — Safe process priority manager with FULL ROLLBACK.
Unlike typical optimizers that permanently leave apps throttled, this snapshots
every modified PID's original priority and restores it cleanly when Boost ends.
"""

from nexus_optimizer.core.bindings import IS_WINDOWS, kernel32
from nexus_optimizer.core.handles import SafeHandle

HIGH_PRIORITY_CLASS = 0x00000080
NORMAL_PRIORITY_CLASS = 0x00000020
BELOW_NORMAL_PRIORITY_CLASS = 0x00004000
IDLE_PRIORITY_CLASS = 0x00000040

PROCESS_SET_INFORMATION = 0x0200
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

SYSTEM_CRITICAL = {
    "csrss.exe", "wininit.exe", "services.exe", "lsass.exe",
    "svchost.exe", "smss.exe", "dwm.exe", "system", "explorer.exe",
}

try:
    import psutil
except ImportError:
    psutil = None


class SchedulerManager:
    def __init__(self):
        # pid -> (process_name, original_priority_class)
        self._saved_priorities: dict[int, tuple[str, int]] = {}

    def _get_priority(self, pid: int) -> int | None:
        if IS_WINDOWS and kernel32:
            h_proc = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            if not h_proc:
                return None
            with SafeHandle(h_proc) as handle:
                val = kernel32.GetPriorityClass(handle)
                return int(val) if val else None
        if psutil:
            try:
                return int(psutil.Process(pid).nice())
            except Exception:
                return None
        return None

    def _set_priority(self, pid: int, priority: int) -> bool:
        if IS_WINDOWS and kernel32:
            h_proc = kernel32.OpenProcess(PROCESS_SET_INFORMATION, False, pid)
            if not h_proc:
                return False
            with SafeHandle(h_proc) as handle:
                return bool(kernel32.SetPriorityClass(handle, priority))
        if psutil:
            try:
                psutil.Process(pid).nice(priority)
                return True
            except Exception:
                return False
        return False

    def apply_priority(self, pid: int, name: str, target_priority: int) -> bool:
        """Applies a priority class while remembering the original value for undo."""
        lower = (name or "").lower()
        if not lower or lower in SYSTEM_CRITICAL:
            return False

        if pid not in self._saved_priorities:
            orig = self._get_priority(pid)
            if orig is not None:
                self._saved_priorities[pid] = (name, orig)

        return self._set_priority(pid, target_priority)

    def boost_game(self, pid: int, name: str) -> bool:
        """Elevates a game safely to HIGH (never REALTIME, which can freeze Windows)."""
        return self.apply_priority(pid, name, HIGH_PRIORITY_CLASS)

    def throttle_app(self, pid: int, name: str) -> bool:
        """Softly lowers background apps to BELOW_NORMAL (avoids starving audio/calls)."""
        return self.apply_priority(pid, name, BELOW_NORMAL_PRIORITY_CLASS)

    def restore_all(self) -> int:
        """Restores every modified process back to its original priority class."""
        restored = 0
        for pid, (_name, orig) in list(self._saved_priorities.items()):
            if self._set_priority(pid, orig):
                restored += 1
        self._saved_priorities.clear()
        return restored

    @property
    def modified_count(self) -> int:
        return len(self._saved_priorities)

    def snapshot_summary(self) -> list[str]:
        return [f"{name} (PID {pid})" for pid, (name, _) in self._saved_priorities.items()]
