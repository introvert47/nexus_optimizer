"""
handles.py — Safe Windows HANDLE context manager.
Fixed bug where wintypes.HANDLE(-1) was compared directly to int -1.
"""

from nexus_optimizer.core.bindings import IS_WINDOWS, kernel32

_INVALID_VALUES = {None, 0, -1, 0xFFFFFFFF, 0xFFFFFFFFFFFFFFFF}


class SafeHandle:
    def __init__(self, handle, owned: bool = True):
        self.handle = handle
        self.owned = owned

    @property
    def is_valid(self) -> bool:
        if not self.handle:
            return False
        raw = getattr(self.handle, "value", self.handle)
        return raw not in _INVALID_VALUES

    def __enter__(self):
        return self.handle

    def __exit__(self, exc_type, exc_val, exc_tb):
        if IS_WINDOWS and kernel32 and self.owned and self.is_valid:
            try:
                kernel32.CloseHandle(self.handle)
            except Exception:
                pass
        return False
