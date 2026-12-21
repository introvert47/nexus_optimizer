"""
power_manager.py — Safe Windows power plan switching with automatic rollback.
Fixes PowerGetActiveScheme signature bug and leaks from v1.
"""

import ctypes
from nexus_optimizer.core.bindings import GUID, IS_WINDOWS, kernel32, powrprof

GUID_BALANCED = "381b4222-f694-41f0-9685-ff5bb260df2e"
GUID_HIGH_PERFORMANCE = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"
GUID_ULTIMATE_PERFORMANCE = "e9a42b02-d5df-448d-aa00-03f14749eb61"
GUID_POWER_SAVER = "a1841308-3541-4fab-bc81-f71556f20b4a"

PLAN_NAMES = {
    GUID_BALANCED: "Balanced",
    GUID_HIGH_PERFORMANCE: "High Performance",
    GUID_ULTIMATE_PERFORMANCE: "Ultimate Performance",
    GUID_POWER_SAVER: "Power Saver",
}


class PowerManager:
    def __init__(self):
        self.original_scheme = None

    def get_active_scheme(self) -> str:
        """Returns the active power scheme GUID string, or '' on failure."""
        if not IS_WINDOWS or not powrprof:
            return ""
        p_guid = ctypes.POINTER(GUID)()
        status = powrprof.PowerGetActiveScheme(None, ctypes.byref(p_guid))
        if status != 0 or not p_guid:
            return ""
        try:
            return p_guid.contents.to_string()
        finally:
            if kernel32:
                kernel32.LocalFree(p_guid)

    def get_active_plan_name(self) -> str:
        g = self.get_active_scheme().lower().strip("{}")
        if not g:
            return "Unavailable" if not IS_WINDOWS else "Unknown"
        return PLAN_NAMES.get(g, f"Custom ({g[:8]}…)")

    def set_power_scheme(self, guid_str: str) -> bool:
        if not IS_WINDOWS or not powrprof:
            return False
        try:
            g = GUID.from_string(guid_str)
            return powrprof.PowerSetActiveScheme(None, ctypes.byref(g)) == 0
        except Exception:
            return False

    def boost_power_plan(self) -> tuple[bool, str]:
        """Saves original power plan and switches to Ultimate or High Performance."""
        if not IS_WINDOWS:
            return False, "Windows only"
        if self.original_scheme is None:
            self.original_scheme = self.get_active_scheme() or GUID_BALANCED

        if self.set_power_scheme(GUID_ULTIMATE_PERFORMANCE):
            return True, "Ultimate Performance"
        if self.set_power_scheme(GUID_HIGH_PERFORMANCE):
            return True, "High Performance"
        return False, "Could not switch plan"

    def restore_power_plan(self) -> tuple[bool, str]:
        """Restores the power plan that was active before boosting."""
        if not IS_WINDOWS:
            return False, "Windows only"
        target = self.original_scheme or GUID_BALANCED
        ok = self.set_power_scheme(target)
        if ok:
            name = PLAN_NAMES.get(target.lower().strip("{}"), "Original plan")
            self.original_scheme = None
            return True, name
        return False, "Restore failed"
