"""
main.py — Nexus Optimizer v2 entrypoint.
Works both from Python source and when packaged with PyInstaller (no broken `-c` detached hack).
Usage:
  python -m nexus_optimizer.main          # Launch modern dark GUI (default)
  python -m nexus_optimizer.main --cli    # Lightweight terminal mode
"""

import argparse
import sys

from nexus_optimizer.core.config import APP_NAME, APP_VERSION, load_config
from nexus_optimizer.core.privileges import is_admin
from nexus_optimizer.engine import OptimizationEngine
from nexus_optimizer.managers.maintenance_manager import MaintenanceManager, format_bytes


def run_cli():
    cfg = load_config()
    maint = MaintenanceManager()
    engine = OptimizationEngine(cfg, on_log=lambda m: print(f"  {m}"))

    print("=" * 56)
    print(f"  {APP_NAME} v{APP_VERSION}  [CLI Mode]")
    print(f"  Admin Privileges: {'YES' if is_admin() else 'NO (some tweaks limited)'}")
    print("=" * 56)
    print("  1) Start Smart Game Watcher (auto-boost & auto-restore)")
    print("  2) Scan Junk Files (dry-run preview)")
    print("  3) Clean Selected Junk Files")
    print("  4) Flush DNS Cache")
    print("  5) Quit")
    print("-" * 56)

    while True:
        choice = input("Choose (1-5): ").strip()
        if choice == "1":
            engine.start_background()
            print("Press Enter anytime to stop and restore your system...")
            input()
            engine.stop()
        elif choice == "2":
            rows = maint.scan_targets(cfg)
            total = sum(max(0, r["bytes"]) for r in rows)
            for r in rows:
                fc = "N/A" if r["files"] < 0 else str(r["files"])
                print(f"  - {r['label']}: {fc} files, {format_bytes(r['bytes'])}")
            print(f"  Estimated reclaimable: {format_bytes(total)}")
        elif choice == "3":
            maint.clean_selected(cfg, log=print)
        elif choice == "4":
            maint.flush_dns(print)
        elif choice == "5":
            break
        else:
            print("Invalid choice.")


def main():
    parser = argparse.ArgumentParser(description=f"{APP_NAME} v{APP_VERSION}")
    parser.add_argument("--cli", action="store_true", help="Run in terminal CLI mode instead of GUI")
    args = parser.parse_args()

    if args.cli:
        run_cli()
        return

    try:
        from nexus_optimizer.gui import launch_gui
        launch_gui()
    except Exception as exc:
        print(f"GUI unavailable ({exc}). Falling back to CLI mode.")
        run_cli()


if __name__ == "__main__":
    main()
