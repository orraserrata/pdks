import win32serviceutil
import win32service
import win32event
import servicemanager
import sys
import os
import logging

# Proje kökü
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
os.chdir(SCRIPT_DIR)
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from src.sync_logging import setup_logging
from src.sync import main as sync_main


class PDKSSyncService(win32serviceutil.ServiceFramework):
    _svc_name_ = "PDKSSyncService"
    _svc_display_name_ = "PDKS Sync Service"
    _svc_description_ = "PDKS cihazından veri senkronizasyonu servisi"

    def __init__(self, args):
        win32serviceutil.ServiceFramework.__init__(self, args)
        self.hWaitStop = win32event.CreateEvent(None, 0, 0, None)
        os.chdir(SCRIPT_DIR)
        setup_logging("sync.log", also_console=False)

    def SvcStop(self):
        self.ReportServiceStatus(win32service.SERVICE_STOP_PENDING)
        win32event.SetEvent(self.hWaitStop)

    def SvcDoRun(self):
        servicemanager.LogMsg(
            servicemanager.EVENTLOG_INFORMATION_TYPE,
            servicemanager.PYS_SERVICE_STARTED,
            (self._svc_name_, ""),
        )
        self.main()

    def main(self):
        interval_ms = int(os.getenv("SYNC_INTERVAL_SECONDS", "300")) * 1000
        logging.info(
            "PDKS Sync Service başlatıldı - her %s ms'de bir (cihaz: %s)",
            interval_ms,
            os.getenv("DEVICE_IP", "tanımsız"),
        )

        # İlk sync hemen
        try:
            logging.info("Sync başlatılıyor...")
            sync_main()
            logging.info("Sync tamamlandı")
        except Exception as e:
            logging.exception("Sync error: %s", e)

        while True:
            rc = win32event.WaitForSingleObject(self.hWaitStop, interval_ms)
            if rc == win32event.WAIT_OBJECT_0:
                logging.info("PDKS Sync Service durduruldu")
                break
            try:
                logging.info("Sync başlatılıyor...")
                sync_main()
                logging.info("Sync tamamlandı")
            except Exception as e:
                logging.exception("Sync error: %s", e)


if __name__ == "__main__":
    if len(sys.argv) == 1:
        servicemanager.Initialize()
        servicemanager.PrepareToHostSingle(PDKSSyncService)
        servicemanager.StartServiceCtrlDispatcher()
    else:
        win32serviceutil.HandleCommandLine(PDKSSyncService)
