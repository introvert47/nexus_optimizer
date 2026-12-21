"""
config.py — Persistent JSON configuration for Nexus Optimizer v2.5.
Stores game watchlist, background apps to softly throttle, UI theme, and safety preferences.
"""

import json
import os
from pathlib import Path

APP_NAME = "Nexus Optimizer"
APP_VERSION = "2.5.0"

DEFAULT_GAMES = [
    "Minecraft.Windows.exe",
    "javaw.exe",
    "ForzaHorizon4.exe",
    "ForzaHorizon5.exe",
    "GTA5.exe",
    "VALORANT-Win64-Shipping.exe",
    "cs2.exe",
    "FortniteClient-Win64-Shipping.exe",
    "r5apex.exe",
]

DEFAULT_THROTTLE = [
    "chrome.exe",
    "msedge.exe",
    "firefox.exe",
    "opera.exe",
    "spotify.exe",
    "OneDrive.exe",
]

ACCENT_THEMES = {
    "violet": {"primary": "#7c5cff", "hover": "#9276ff", "soft": "#282246"},
    "cyan":   {"primary": "#06b6d4", "hover": "#22d3ee", "soft": "#10323c"},
    "emerald":{"primary": "#10b981", "hover": "#34d399", "soft": "#123428"},
    "amber":  {"primary": "#f59e0b", "hover": "#fbbf24", "soft": "#3a2d14"},
}

DEFAULT_CONFIG = {
    "games": DEFAULT_GAMES,
    "throttle_apps": DEFAULT_THROTTLE,
    "switch_power_plan": True,
    "throttle_background": True,
    "trim_ram_on_boost": True,
    "auto_restore_on_exit": True,
    "poll_interval_sec": 2.0,
    "accent_theme": "violet",
    "clean_system_temp": True,
    "clean_user_temp": True,
    "clean_recycle_bin": False,
    "clean_prefetch": False,
    "clean_shader_cache": False,
}


def get_config_path() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    folder = Path(base) / "NexusOptimizer"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / "config.json"


def load_config() -> dict:
    path = get_config_path()
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    if path.exists():
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                cfg.update({k: v for k, v in saved.items() if k in DEFAULT_CONFIG})
        except Exception:
            pass
    if cfg.get("accent_theme") not in ACCENT_THEMES:
        cfg["accent_theme"] = "violet"
    return cfg


def save_config(cfg: dict) -> bool:
    try:
        path = get_config_path()
        clean = {k: cfg.get(k, v) for k, v in DEFAULT_CONFIG.items()}
        path.write_text(json.dumps(clean, indent=2), encoding="utf-8")
        return True
    except Exception:
        return False
