"""Kurulum / exe yolları (geliştirme vs PyInstaller frozen)."""
from __future__ import annotations

import os
import sys


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def get_base_dir() -> str:
    """
    Çalışma / config dizini:
    - Frozen agent/setup: exe'nin bulunduğu klasör
    - Geliştirme: proje kökü (src/ üstü)
    """
    if is_frozen():
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def get_bundle_dir() -> str:
    """PyInstaller geçici/extract dizini (_MEIPASS) veya proje kökü."""
    if is_frozen() and hasattr(sys, "_MEIPASS"):
        return sys._MEIPASS  # type: ignore[attr-defined]
    return get_base_dir()


def env_path() -> str:
    return os.path.join(get_base_dir(), ".env")


def load_env() -> str:
    path = env_path()
    try:
        from dotenv import load_dotenv

        load_dotenv(path, override=True)
    except Exception:
        pass
    return path
