from __future__ import annotations
from typing import Callable, Optional
from PyQt5.QtCore import QObject, QThread, pyqtSignal

from core.utils.config import DB_PATH
from core.utils.logger import log_info, log_exception as log_error

from .service import ProductionService

class ProductionWorker(QObject):
    progress = pyqtSignal(int, str)
    error    = pyqtSignal(str)
    finished = pyqtSignal(dict)

    def __init__(self, product_id: int, amount: float, db_path: str = DB_PATH, dry_run: bool = False):
        super().__init__()
        self.product_id = int(product_id)
        self.amount     = float(amount)
        self.db_path    = db_path
        self.dry_run    = dry_run
        self._abort     = False
        self._service   = ProductionService(db_path)

    def abort(self):
        self._abort = True

    def _aborted(self) -> bool:
        return self._abort

    def run(self):
        # Service'i progress ve abort entegrasyonu ile kullan
        res = self._service.perform_production(
            self.product_id,
            self.amount,
            dry_run=self.dry_run,
            progress_cb=lambda pct, msg: self.progress.emit(pct, msg),
            abort_flag=self._aborted,
        )
        if "error" in res and res["error"]:
            self.error.emit(res["error"])
        else:
            self.finished.emit(res)


class ProductionRunner:
    def __init__(self, product_id: int, amount: float, db_path: str = DB_PATH, dry_run: bool = False):
        self.thread = QThread()
        self.worker = ProductionWorker(product_id, amount, db_path, dry_run)
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.finished.connect(self._on_finished)
        self.worker.error.connect(self._on_error)
        self.worker.progress.connect(self._on_progress)
        self.progress_cb: Optional[Callable[[int, str], None]] = None
        self.finished_cb: Optional[Callable[[dict], None]] = None
        self.error_cb: Optional[Callable[[str], None]] = None

    def start(self):
        log_info(f"Üretim thread başladı | ürün_id={self.worker.product_id} | miktar={self.worker.amount} | dry_run={self.worker.dry_run}")
        self.thread.start()

    def stop(self):
        try:
            self.worker.abort()
        except Exception:
            pass
        self.thread.quit()
        self.thread.wait(3000)
        log_info("Üretim thread bitti.")

    def _on_progress(self, pct, msg):
        if callable(self.progress_cb):
            self.progress_cb(pct, msg)

    def _on_finished(self, summary):
        self.thread.quit()
        self.thread.wait(3000)
        if callable(self.finished_cb):
            self.finished_cb(summary)
        log_info("Üretim tamamlandı.")

    def _on_error(self, msg):
        self.thread.quit()
        self.thread.wait(3000)
        if callable(self.error_cb):
            self.error_cb(msg)
        log_error(f"Üretim hata ile sonlandı: {msg}")
