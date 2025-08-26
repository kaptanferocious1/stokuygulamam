from __future__ import annotations
import sqlite3
from PyQt5.QtCore import Qt, QDateTime
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QDoubleSpinBox,
    QPushButton, QProgressBar, QTextEdit, QCheckBox, QMessageBox
)

from core.utils.config import DB_PATH
from core.utils.logger import log_exception

from .types import PREC_DECIMALS, PREC_MAX, PREC_STEP
from .helpers import fmt_qty
from .runner import ProductionRunner
from .service import ProductionService

class UretimBaslatDialog(QDialog):
    def __init__(self, urun_id: int | None = None, urun_adi: str | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Üretim Başlat (ID tabanlı)")
        self.setMinimumWidth(520)
        self._ext_urun_id = urun_id
        self._ext_urun_adi = urun_adi

        main = QVBoxLayout(self)

        row1 = QHBoxLayout()
        row1.addWidget(QLabel("Bitmiş Ürün:"))
        self.cmb_urun = QComboBox()
        row1.addWidget(self.cmb_urun, 1)
        main.addLayout(row1)

        row2 = QHBoxLayout()
        row2.addWidget(QLabel("Miktar:"))
        self.spn_miktar = QDoubleSpinBox()
        self.spn_miktar.setDecimals(PREC_DECIMALS)
        self.spn_miktar.setMinimum(0.0)
        self.spn_miktar.setMaximum(PREC_MAX)
        self.spn_miktar.setSingleStep(PREC_STEP)
        self.spn_miktar.setValue(1.0)
        row2.addWidget(self.spn_miktar)
        self.chk_dry = QCheckBox("Kuru koşu (dry-run)")
        row2.addWidget(self.chk_dry)
        main.addLayout(row2)

        row3 = QHBoxLayout()
        self.btn_baslat = QPushButton("Başlat")
        self.btn_kapat = QPushButton("Kapat")
        self.btn_baslat.clicked.connect(self._start)
        self.btn_kapat.clicked.connect(self._close_dialog)
        row3.addWidget(self.btn_baslat)
        row3.addStretch(1)
        row3.addWidget(self.btn_kapat)
        main.addLayout(row3)

        self.progress = QProgressBar()
        main.addWidget(self.progress)
        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.setPlaceholderText("İşlem günlükleri burada…")
        main.addWidget(self.log)

        self.svc = ProductionService(DB_PATH)
        self._load_products()
        self._apply_external_selection()
        self.runner = None

    # ---- Ürün yükleme (yalnızca reçetesi olanlar) ----
    def _load_products(self):
        rows = []
        try:
            rows = self.svc.list_products_with_recipe()
            if not rows:
                QMessageBox.information(self, "Bilgi", "Reçete tanımlı bitmiş ürün bulunamadı.")
        except Exception:
            log_exception("Ürün listesi (ID) yüklenemedi")
            QMessageBox.critical(self, "Hata", "Ürünler yüklenemedi.")

        self.cmb_urun.clear()
        for r in rows:
            self.cmb_urun.addItem(str(r["urun_adi"]), int(r["id"]))

    def _apply_external_selection(self):
        if self._ext_urun_id is not None:
            idx = self.cmb_urun.findData(int(self._ext_urun_id))
            if idx >= 0:
                self.cmb_urun.setCurrentIndex(idx)
            self.cmb_urun.setEnabled(False)
        elif self._ext_urun_adi:
            idx = self.cmb_urun.findText(self._ext_urun_adi, Qt.MatchFixedString)
            if idx >= 0:
                self.cmb_urun.setCurrentIndex(idx)

    # ---- Başlat/İptal ----
    def _start(self):
        if self.cmb_urun.currentIndex() < 0:
            QMessageBox.warning(self, "Uyarı", "Önce bitmiş ürün seçin.")
            return

        product_id = int(self.cmb_urun.currentData())
        amount = float(self.spn_miktar.value())
        dry_run = self.chk_dry.isChecked()

        self._set_running_state(True)
        self.progress.setValue(0)
        self.log.append(f"İşlem başlatılıyor… (miktar: {fmt_qty(amount)})")

        self.runner = ProductionRunner(product_id=product_id, amount=amount, db_path=DB_PATH, dry_run=dry_run)
        self.runner.progress_cb = lambda pct, msg: (self.progress.setValue(pct), self.log.append(msg))

        def _done(summary):
            self.progress.setValue(100)
            if summary.get("dry_run"):
                lines = [
                    "Kuru koşu tamamlandı:",
                    f"- Üretilecek: {fmt_qty(summary.get('amount', 0.0))}",
                    "- Tüketilecek hammaddeler:",
                ]
                for mid, need in summary.get("consumed", []):
                    lines.append(f"  • id={mid} → {fmt_qty(need)}")
                self.log.append("\n".join(lines))
                QMessageBox.information(self, "Dry-Run", "Kuru koşu tamamlandı. Envanter değiştirilmedi.")
            else:
                self.log.append("Üretim tamamlandı.")
                QMessageBox.information(self, "Tamam", f"Üretildi: {fmt_qty(summary.get('amount', 0.0))}")
            self._set_running_state(False)

        def _err(msg):
            self.log.append(f"Hata: {msg}")
            QMessageBox.critical(self, "Hata", str(msg))
            self._set_running_state(False)

        self.runner.finished_cb = _done
        self.runner.error_cb = _err
        self.runner.start()

    def _set_running_state(self, running: bool):
        self.btn_baslat.setEnabled(not running)  # Python 'not' kullanırız; aşağı satırda doğru hali var
        self.btn_baslat.setEnabled(not running)
        self.cmb_urun.setEnabled((not running) and self._ext_urun_id is None)
        self.spn_miktar.setEnabled(not running)
        self.chk_dry.setEnabled(not running)
        self.btn_kapat.setEnabled(not running)

    def _close_dialog(self):
        if self.runner:
            self.runner.stop()
            self.runner = None
        self.accept()

    def closeEvent(self, event):
        try:
            if self.runner:
                self.runner.stop()
                self.runner = None
        finally:
            event.accept()
