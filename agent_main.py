"""
PDKS Sync ajanı giriş noktası (PyInstaller → PDKSSync.exe).
Hedef PC'de Python gerekmez.
"""
from __future__ import annotations

import logging
import os
import sys
import time

# Önce yollar ve .env (sync import edilmeden önce)
from src.app_paths import get_base_dir, load_env
from src.sync_logging import setup_logging


def _config_problems() -> list[str]:
    url = os.getenv("SUPABASE_URL", "").strip()
    key = os.getenv("SUPABASE_SERVICE_KEY", "").strip()
    ip = os.getenv("DEVICE_IP", "").strip()
    port = os.getenv("DEVICE_PORT", "").strip()
    problems: list[str] = []
    if not url:
        problems.append("Supabase URL boş.")
    elif not url.startswith("https://"):
        problems.append("Supabase URL geçersiz.")
    if len(key) < 20:
        problems.append("Service Role key boş veya eksik.")
    parts = ip.split(".")
    if not ip:
        problems.append("Cihaz IP boş.")
    elif len(parts) != 4 or not all(p.isdigit() and 0 <= int(p) <= 255 for p in parts):
        problems.append("Cihaz IP geçersiz.")
    if not port.isdigit() or not (1 <= int(port) <= 65535):
        problems.append("Port boş veya geçersiz.")
    return problems


def main() -> None:
    base = get_base_dir()
    os.chdir(base)
    load_env()
    setup_logging("sync.log", also_console=True)

    try:
        from src.sync import main as sync_once
    except Exception:
        logging.exception("Sync modülü yüklenemedi")
        sync_once = None

    try:
        interval = max(30, int(os.getenv("SYNC_INTERVAL_SECONDS", "300")))
    except ValueError:
        interval = 300
    logging.info(
        "PDKS Sync ajanı başladı | dir=%s | cihaz=%s | aralık=%ss",
        base,
        os.getenv("DEVICE_IP", "?"),
        interval,
    )

    while True:
        problems = _config_problems()
        if sync_once is None:
            logging.error("Sync modülü yüklenemediği için tur atlandı.")
        elif problems:
            logging.error("Sync başlatılmadı. %s", " ".join(problems))
        else:
            try:
                logging.info("Sync başlatılıyor...")
                if sync_once():
                    logging.info("Sync tamamlandı")
            except Exception:
                logging.exception("Sync döngü hatası")
            for handler in logging.getLogger().handlers:
                try:
                    handler.flush()
                except Exception:
                    pass
        logging.info("%s saniye bekleniyor...", interval)
        time.sleep(interval)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(0)
