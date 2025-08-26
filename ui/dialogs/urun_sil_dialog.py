from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QLabel, QPushButton, QMessageBox, QHBoxLayout
)
import sqlite3
from core.utils.config import DB_PATH
from core.utils.logger import log_info, log_error, log_exception


class UrunSilDialog(QDialog):
    def __init__(self, urun_id, urun_adi=None):
        super().__init__()
        self.setWindowTitle("Ürünü Sil")
        self.setFixedWidth(350)
        self.urun_id = int(urun_id)
        self.urun_adi = urun_adi

        layout = QVBoxLayout()
        self.label = QLabel(f"❗ '{self.urun_adi or 'Seçili ürün'}' silinsin mi?")
        layout.addWidget(self.label)

        btn_layout = QHBoxLayout()
        self.btn_iptal = QPushButton("İptal")
        self.btn_sil = QPushButton("🗑 Sil")
        btn_layout.addWidget(self.btn_iptal)
        btn_layout.addWidget(self.btn_sil)

        self.btn_sil.clicked.connect(self.sil)
        self.btn_iptal.clicked.connect(self.reject)

        layout.addLayout(btn_layout)
        self.setLayout(layout)

    def sil(self):
        # Kullanıcıdan emin misiniz? onayı
        yanit = QMessageBox.question(
            self, "Onay", 
            f"'{self.urun_adi or 'Seçili ürün'}' kalıcı olarak silinecek.\nBu işlem geri alınamaz.\n\nDevam edilsin mi?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        if yanit != QMessageBox.Yes:
            return

        try:
            with sqlite3.connect(DB_PATH, timeout=5) as conn:
                cur = conn.cursor()
                cur.execute("PRAGMA foreign_keys = ON;")
                cur.execute("PRAGMA journal_mode = WAL;")
                cur.execute("PRAGMA busy_timeout = 5000;")

                # Önce ürün var mı kontrol et
                cur.execute("SELECT urun_adi FROM urunler WHERE id = ?", (self.urun_id,))
                row = cur.fetchone()
                if not row:
                    QMessageBox.warning(self, "Uyarı", "Ürün zaten mevcut değil.")
                    return

                urun_adi_db = row[0]

                # Silme işlemi
                cur.execute("DELETE FROM urunler WHERE id = ?", (self.urun_id,))
                if cur.rowcount == 0:
                    raise RuntimeError("Ürün silinemedi.")

                conn.commit()

            log_info(f"Ürün silindi | ID: {self.urun_id} | Adı: {urun_adi_db}")
            QMessageBox.information(self, "Başarılı", f"'{urun_adi_db}' silindi.")
            self.accept()

        except Exception:
            log_exception(f"Ürün silinemedi | ID: {self.urun_id}")
            QMessageBox.critical(self, "Hata", "Silme işlemi sırasında beklenmeyen bir hata oluştu.")
            self.reject()
