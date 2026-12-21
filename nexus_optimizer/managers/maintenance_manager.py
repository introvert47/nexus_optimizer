"""
maintenance_manager.py — Safe Junk Cleaner (with Dry-Run Scan), DNS flush,
and non-blocking streaming DISM/SFC/CHKDSK diagnostics.
"""

import ctypes
import os
import shutil
import subprocess
from pathlib import Path
from typing import Callable

from nexus_optimizer.core.bindings import IS_WINDOWS


def format_bytes(num_bytes: int) -> str:
    val = float(max(0, num_bytes))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if val < 1024 or unit == "TB":
            return f"{val:.1f} {unit}" if unit != "B" else f"{int(val)} B"
        val /= 1024
    return f"{val:.1f} TB"


class MaintenanceManager:
    def __init__(self):
        self.user_temp = os.environ.get("TEMP") or os.environ.get("TMP") or "/tmp"
        self.system_temp = r"C:\Windows\Temp" if IS_WINDOWS else ""
        self.prefetch = r"C:\Windows\Prefetch" if IS_WINDOWS else ""
        local_app = os.environ.get("LOCALAPPDATA") or ""
        self.shader_dirs = [
            str(Path(local_app) / "D3DSCache"),
            str(Path(local_app) / "NVIDIA" / "DXCache"),
            str(Path(local_app) / "AMD" / "DxCache"),
        ] if IS_WINDOWS and local_app else []

    def _scan_dir(self, folder: str) -> tuple[int, int]:
        if not folder or not os.path.isdir(folder):
            return 0, 0
        count = 0
        total = 0
        for root, dirs, files in os.walk(folder, topdown=True):
            for fname in files:
                fpath = os.path.join(root, fname)
                try:
                    total += os.path.getsize(fpath)
                    count += 1
                except OSError:
                    continue
        return count, total

    def scan_targets(self, cfg: dict) -> list[dict]:
        """Dry-run scan: returns exact file counts and bytes reclaimable per category."""
        results = []
        if cfg.get("clean_user_temp", True):
            c, b = self._scan_dir(self.user_temp)
            results.append({"key": "user_temp", "label": "User Temp Files", "files": c, "bytes": b, "safe": True})
        if cfg.get("clean_system_temp", True) and self.system_temp:
            c, b = self._scan_dir(self.system_temp)
            results.append({"key": "system_temp", "label": "Windows System Temp", "files": c, "bytes": b, "safe": True})
        if cfg.get("clean_shader_cache", False) and self.shader_dirs:
            c, b = 0, 0
            for d in self.shader_dirs:
                dc, db = self._scan_dir(d)
                c += dc
                b += db
            results.append({"key": "shader_cache", "label": "GPU Shader Cache (rebuilds on play)", "files": c, "bytes": b, "safe": True})
        if cfg.get("clean_prefetch", False) and self.prefetch:
            c, b = self._scan_dir(self.prefetch)
            results.append({"key": "prefetch", "label": "Prefetch (optional — off by default)", "files": c, "bytes": b, "safe": False})
        if cfg.get("clean_recycle_bin", False) and IS_WINDOWS:
            results.append({"key": "recycle_bin", "label": "Empty Recycle Bin", "files": -1, "bytes": 0, "safe": True})
        return results

    def _clear_dir(self, folder: str) -> tuple[int, int, int]:
        """Returns (deleted_files, freed_bytes, skipped_locked)."""
        if not folder or not os.path.isdir(folder):
            return 0, 0, 0
        deleted = 0
        freed = 0
        skipped = 0
        for item in os.listdir(folder):
            path = os.path.join(folder, item)
            try:
                if os.path.isfile(path) or os.path.islink(path):
                    sz = os.path.getsize(path)
                    os.unlink(path)
                    deleted += 1
                    freed += sz
                elif os.path.isdir(path):
                    fc, fb = self._scan_dir(path)
                    shutil.rmtree(path, ignore_errors=False)
                    deleted += fc
                    freed += fb
            except OSError:
                skipped += 1
        return deleted, freed, skipped

    def clean_selected(self, cfg: dict, log: Callable[[str], None] | None = None) -> dict:
        def emit(msg: str):
            if log:
                log(msg)

        total_deleted = 0
        total_freed = 0
        total_skipped = 0

        targets = []
        if cfg.get("clean_user_temp", True):
            targets.append(("User Temp", self.user_temp))
        if cfg.get("clean_system_temp", True) and self.system_temp:
            targets.append(("System Temp", self.system_temp))
        if cfg.get("clean_shader_cache", False) and self.shader_dirs:
            for d in self.shader_dirs:
                if os.path.isdir(d):
                    targets.append((f"Shader Cache ({Path(d).parent.name})", d))
        if cfg.get("clean_prefetch", False) and self.prefetch:
            targets.append(("Prefetch", self.prefetch))

        for label, folder in targets:
            emit(f"Cleaning {label} ({folder})...")
            d, f, s = self._clear_dir(folder)
            total_deleted += d
            total_freed += f
            total_skipped += s
            emit(f"  -> Removed {d} files ({format_bytes(f)}), skipped {s} in-use.")

        if cfg.get("clean_recycle_bin", False) and IS_WINDOWS:
            try:
                # SHERB_NOCONFIRMATION | SHERB_NOPROGRESSUI | SHERB_NOSOUND
                res = ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 0x07)
                emit("  -> Recycle Bin emptied." if res == 0 else "  -> Recycle Bin already empty or skipped.")
            except Exception as e:
                emit(f"  -> Recycle Bin error: {e}")

        emit(f"Done! Freed {format_bytes(total_freed)} across {total_deleted} files.")
        return {"deleted": total_deleted, "freed_bytes": total_freed, "skipped": total_skipped}

    def flush_dns(self, log: Callable[[str], None]) -> bool:
        if not IS_WINDOWS:
            log("Flush DNS is only available on Windows.")
            return False
        try:
            proc = subprocess.run(["ipconfig", "/flushdns"], capture_output=True, text=True, timeout=15)
            out = (proc.stdout or proc.stderr or "").strip()
            log(out or "DNS cache flushed.")
            return proc.returncode == 0
        except Exception as e:
            log(f"DNS flush failed: {e}")
            return False

    def run_command_stream(self, args: list[str], log: Callable[[str], None], stop_check=None) -> int:
        """Runs a diagnostic command and streams output lines to the GUI callback."""
        if not IS_WINDOWS:
            log(f"[Simulation] Would run: {' '.join(args)}")
            log("System integrity scans run natively on Windows only.")
            return 0

        creationflags = 0x08000000  # CREATE_NO_WINDOW
        try:
            proc = subprocess.Popen(
                args,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                creationflags=creationflags,
                errors="replace",
            )
            assert proc.stdout is not None
            for line in proc.stdout:
                if stop_check and stop_check():
                    proc.terminate()
                    log("Scan cancelled by user.")
                    return -1
                clean = line.strip()
                if clean:
                    log(clean)
            return proc.wait()
        except Exception as e:
            log(f"Failed to run {' '.join(args)}: {e}")
            return -1
