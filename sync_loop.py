import time
import logging
import os
import sys

script_dir = os.path.dirname(os.path.abspath(__file__))
os.chdir(script_dir)
if script_dir not in sys.path:
    sys.path.insert(0, script_dir)

from src.app_paths import load_env
from src.sync_logging import setup_logging
from src.sync import main

load_env()
setup_logging("sync.log")

INTERVAL_SECONDS = int(os.getenv("SYNC_INTERVAL_SECONDS", "300"))


if __name__ == "__main__":
    logging.info(
        "PDKS Sync başlatıldı - her %s saniyede bir çalışacak (cihaz: %s)",
        INTERVAL_SECONDS,
        os.getenv("DEVICE_IP", "tanımsız"),
    )
    while True:
        try:
            logging.info("Sync başlatılıyor...")
            main()
            logging.info("Sync tamamlandı")
        except Exception as e:
            logging.exception("Loop error: %s", e)

        logging.info("%s saniye bekleniyor...", INTERVAL_SECONDS)
        time.sleep(INTERVAL_SECONDS)
