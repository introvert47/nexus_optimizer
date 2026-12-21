"""
engine.py — Nexus Optimizer v2 Smart Boost Engine.
FIXES:
  - Replaced nonexistent proc.set_priority() with safe Windows SetPriorityClass/psutil.nice().
  - Wired together PowerManager, MemoryManager, and SchedulerManager (previously unused).
  - Snapshots & AUTOMATICALLY RESTORES original power plan and process priorities on exit.
"""

import threading
import time
from typing import Callable

from nexus_optimizer.managers.memory_manager import MemoryManager
from nexus_optimizer.managers.power_manager import PowerManager
from nexus_optimizer.managers.scheduler_manager import SchedulerManager

try:
    import psutil
except ImportError:
    psutil = None


class OptimizationEngine:
    def __init__(self, cfg: dict, on_log: Callable[[str], None] | None = None, on_state: Callable[[dict], None] | None = None):
        self.cfg = cfg
        self.on_log = on_log or (lambda msg: None)
        self.on_state = on_state or (lambda st: None)

        self.power = PowerManager()
        self.memory = MemoryManager()
        self.scheduler = SchedulerManager()

        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self.is_running = False
        self.boost_active = False
        self.active_games: list[str] = []

    def _emit_state(self):
        self.on_state({
            "running": self.is_running,
            "boost_active": self.boost_active,
            "active_games": list(self.active_games),
            "modified_pids": self.scheduler.modified_count,
            "plan": self.power.get_active_plan_name(),
        })

    def start_background(self):
        if self.is_running:
            return
        self._stop_event.clear()
        self.is_running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        self.on_log("Smart Game Watcher started. Waiting for a game from your watchlist…")
        self._emit_state()

    def stop(self):
        if not self.is_running:
            return
        self._stop_event.set()
        self.is_running = False
        if self.boost_active and self.cfg.get("auto_restore_on_exit", True):
            self.restore_system()
        self.on_log("Smart Game Watcher stopped.")
        self._emit_state()

    def restore_system(self):
        """Undoes every temporary priority and power-plan change cleanly."""
        restored_procs = self.scheduler.restore_all()
        plan_ok, plan_name = self.power.restore_power_plan()
        self.boost_active = False
        self.active_games = []
        self.on_log(
            f"Restored {restored_procs} process priorit{'y' if restored_procs == 1 else 'ies'}"
            + (f" and power plan ({plan_name})." if plan_ok else ".")
        )
        self._emit_state()

    def _apply_boost(self, found_games: list[tuple[int, str]]):
        game_names_lower = {name.lower() for _, name in found_games}
        throttle_lower = {n.lower() for n in self.cfg.get("throttle_apps", [])}

        if self.cfg.get("switch_power_plan", True):
            ok, plan_name = self.power.boost_power_plan()
            if ok:
                self.on_log(f"Power plan -> {plan_name}")

        boosted = 0
        for pid, name in found_games:
            if self.scheduler.boost_game(pid, name):
                boosted += 1
        if boosted:
            self.on_log(f"Elevated {boosted} game process(es) to High priority.")

        if self.cfg.get("throttle_background", True) and psutil:
            throttled = 0
            for proc in psutil.process_iter(["pid", "name"]):
                try:
                    pname = (proc.info["name"] or "")
                    if pname.lower() in throttle_lower and pname.lower() not in game_names_lower:
                        if self.scheduler.throttle_app(proc.info["pid"], pname):
                            throttled += 1
                except Exception:
                    continue
            if throttled:
                self.on_log(f"Softly lowered {throttled} background app(s) to Below Normal.")

        if self.cfg.get("trim_ram_on_boost", True):
            res = self.memory.smart_trim(exclude_names=game_names_lower)
            if res.get("trimmed", 0) or res.get("standby_purged"):
                self.on_log(
                    f"RAM trimmed ({res['trimmed']} procs, freed ~{res['freed_mb']} MB"
                    + (", standby purged" if res["standby_purged"] else "")
                    + ")."
                )

        self.boost_active = True
        self.active_games = [name for _, name in found_games]
        self._emit_state()

    def boost_now_once(self):
        """Manual one-click boost even if no watchlisted game is running."""
        game_watch = {g.lower() for g in self.cfg.get("games", [])}
        found = self._find_games(game_watch)
        self.on_log("Applying manual Instant Boost…")
        self._apply_boost(found)

    def _find_games(self, watch_lower: set[str]) -> list[tuple[int, str]]:
        found = []
        if not psutil:
            return found
        for proc in psutil.process_iter(["pid", "name"]):
            try:
                pname = proc.info["name"] or ""
                if pname.lower() in watch_lower:
                    found.append((proc.info["pid"], pname))
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        return found

    def _loop(self):
        while not self._stop_event.is_set():
            watch_lower = {g.lower() for g in self.cfg.get("games", [])}
            found = self._find_games(watch_lower)

            if found and not self.boost_active:
                names = ", ".join(sorted({n for _, n in found}))
                self.on_log(f"Detected game: {names} — engaging Smart Boost!")
                self._apply_boost(found)
            elif not found and self.boost_active:
                self.on_log("Game closed — automatically restoring normal system settings…")
                if self.cfg.get("auto_restore_on_exit", True):
                    self.restore_system()
                else:
                    self.boost_active = False
                    self.active_games = []
                    self._emit_state()

            interval = max(1.0, float(self.cfg.get("poll_interval_sec", 2.0)))
            self._stop_event.wait(interval)
