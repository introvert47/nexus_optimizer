"""
bindings.py — Safe Windows API bindings via ctypes.
Gracefully degrades on non-Windows platforms so syntax/unit tests remain runnable.
"""

import ctypes
import sys

IS_WINDOWS = sys.platform == "win32"

kernel32 = None
user32 = None
advapi32 = None
psapi = None
ntdll = None
powrprof = None


class GUID(ctypes.Structure):
    """Windows binary GUID structure."""
    _fields_ = [
        ("Data1", ctypes.c_ulong),
        ("Data2", ctypes.c_ushort),
        ("Data3", ctypes.c_ushort),
        ("Data4", ctypes.c_ubyte * 8),
    ]

    def to_string(self) -> str:
        import uuid
        b = bytes(self.Data4)
        return str(
            uuid.UUID(
                fields=(
                    self.Data1,
                    self.Data2,
                    self.Data3,
                    b[0],
                    b[1],
                    int.from_bytes(b[2:8], "big"),
                )
            )
        ).lower()

    @classmethod
    def from_string(cls, guid_str: str) -> "GUID":
        import uuid
        u = uuid.UUID(guid_str.strip("{}"))
        h = u.hex
        return cls(
            int(h[0:8], 16),
            int(h[8:12], 16),
            int(h[12:16], 16),
            (ctypes.c_ubyte * 8)(*[int(h[i : i + 2], 16) for i in range(16, 32, 2)]),
        )


if IS_WINDOWS:
    from ctypes import wintypes

    NTSTATUS = ctypes.c_long

    kernel32 = ctypes.windll.kernel32
    user32 = ctypes.windll.user32
    advapi32 = ctypes.windll.advapi32
    psapi = ctypes.windll.psapi
    ntdll = ctypes.windll.ntdll
    powrprof = ctypes.windll.powrprof

    kernel32.GetCurrentProcess.argtypes = []
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE

    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE

    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL

    kernel32.LocalFree.argtypes = [wintypes.HLOCAL]
    kernel32.LocalFree.restype = wintypes.HLOCAL

    kernel32.GetLastError.argtypes = []
    kernel32.GetLastError.restype = wintypes.DWORD

    kernel32.SetPriorityClass.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel32.SetPriorityClass.restype = wintypes.BOOL

    kernel32.GetPriorityClass.argtypes = [wintypes.HANDLE]
    kernel32.GetPriorityClass.restype = wintypes.DWORD

    kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
        wintypes.LPWSTR,
        ctypes.POINTER(wintypes.DWORD),
    ]
    kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL

    user32.GetForegroundWindow.argtypes = []
    user32.GetForegroundWindow.restype = wintypes.HWND

    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD

    advapi32.OpenProcessToken.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.HANDLE),
    ]
    advapi32.OpenProcessToken.restype = wintypes.BOOL

    advapi32.LookupPrivilegeValueW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_void_p]
    advapi32.LookupPrivilegeValueW.restype = wintypes.BOOL

    advapi32.AdjustTokenPrivileges.argtypes = [
        wintypes.HANDLE,
        wintypes.BOOL,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.c_void_p,
        ctypes.c_void_p,
    ]
    advapi32.AdjustTokenPrivileges.restype = wintypes.BOOL

    psapi.EmptyWorkingSet.argtypes = [wintypes.HANDLE]
    psapi.EmptyWorkingSet.restype = wintypes.BOOL

    ntdll.NtSetSystemInformation.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_ulong]
    ntdll.NtSetSystemInformation.restype = NTSTATUS

    # FIXED: PowerGetActiveScheme returns a pointer to a LocalAlloc'd GUID* (not LPWSTR)
    powrprof.PowerGetActiveScheme.argtypes = [wintypes.HANDLE, ctypes.POINTER(ctypes.POINTER(GUID))]
    powrprof.PowerGetActiveScheme.restype = wintypes.DWORD

    powrprof.PowerSetActiveScheme.argtypes = [wintypes.HANDLE, ctypes.POINTER(GUID)]
    powrprof.PowerSetActiveScheme.restype = wintypes.DWORD
