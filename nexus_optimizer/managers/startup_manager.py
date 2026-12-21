"""
startup_manager.py — Read-only inspector for Windows Startup programs.
Helps users spot heavy startup bloat safely without blindly breaking registry keys.
"""

import os
from pathlib import Path
from nexus_optimizer.core.bindings import IS_WINDOWS


def list_startup_items() -> list[dict]:
    """Returns a list of {'name', 'command', 'source'} startup entries."""
    items: list[dict] = []
    if not IS_WINDOWS:
        return [
            {"name": "Preview Mode", "command": "Run on Windows to inspect real startup items", "source": "Info"}
        ]

    import winreg

    reg_targets = [
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", "User Registry"),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Run", "Machine Registry"),
    ]
    for root, subkey, label in reg_targets:
        try:
            with winreg.OpenKey(root, subkey, 0, winreg.KEY_READ) as key:
                idx = 0
                while True:
                    try:
                        name, value, _ = winreg.EnumValue(key, idx)
                        items.append({"name": str(name), "command": str(value), "source": label})
                        idx += 1
                    except OSError:
                        break
        except OSError:
            continue

    appdata = os.environ.get("APPDATA", "")
    if appdata:
        startup_dir = Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
        if startup_dir.is_dir():
            for entry in startup_dir.iterdir():
                if entry.name.lower() != "desktop.ini":
                    items.append({"name": entry.stem, "command": str(entry), "source": "Startup Folder"})

    items.sort(key=lambda x: x["name"].lower())
    return items
