import sqlite3
import random
import json
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QFormLayout, QLineEdit, QComboBox,
    QDialogButtonBox, QMessageBox, QPushButton, QHBoxLayout,
    QWidget, QLayout, QSizePolicy
)
from PyQt5.QtGui import QDoubleValidator
from PyQt5.QtCore import Qt
from core.utils.config import DB_PATH
from core.utils.logger import log_info, log_exception
from core.services.hareket_service import stok_hareketi_ekle


def _normalize_name(s: str) -> str:
    return " ".join((s or "").split()).casefold()


def pozitif_sayi_mi(deger: str) -> bool:
    try:
        return float(deger.replace(",", ".")) >= 0
    except Exception:
        return False


def _generate_unique_id(cur, low=1000, high=9999, max_try=25):
    for _ in range(max_try):
        cand = random.randint(low, high)
        cur.execute("SELECT 1 FROM urunler WHERE id = ? LIMIT 1", (cand,))
        if cur.fetchone() is None:
            return cand
    raise RuntimeError("Benzersiz ürün ID’si üretilemedi. Lütfen tekrar deneyin.")


class UrunEkleDialog(QDialog):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Yeni Ürün Ekle")
        self.setFixedWidth(420)

        # Root layout
        self.root = QVBoxLayout(self)

        self._ensure_unique_indexes()
        self._ensure_supplier_table()

        # --- Form ---
        self.form = QFormLayout()
        # İçerik değişince pencereyi büyütüp KÜÇÜLTEBİLSİN
        self.form.setSizeConstraint(QLayout.SetFixedSize)

        self.urun_adi = QLineEdit()

        # Ürün tipi
        self.urun_tipi = QComboBox()
        self.urun_tipi.setEditable(True)
        self.yukle_urun_tipleri()

        btn_layout_tip = QHBoxLayout()
        self.btn_yeni_tur = QPushButton("+ Ekle")
        self.btn_sil_tur = QPushButton("- Sil")
        self.btn_yeni_tur.clicked.connect(self.yeni_urun_tipi_ekle)
        self.btn_sil_tur.clicked.connect(self.urun_tipi_sil)
        btn_layout_tip.addWidget(self.btn_yeni_tur)
        btn_layout_tip.addWidget(self.btn_sil_tur)

        self.barkod = QLineEdit()

        # Başlangıç stok (opsiyonel)
        self.miktar = QLineEdit()
        self.miktar.setPlaceholderText("Başlangıç stok (opsiyonel)")
        self.miktar.setValidator(QDoubleValidator(0.0, 1e12, 16, self))

        self.miktar_turu = QComboBox()
        self.miktar_turu.addItems(["LT", "ML", "KG", "ADET"])

        self.min_seviye = QLineEdit()
        self.min_seviye.setValidator(QDoubleValidator(0.0, 1e12, 16, self))
        self.kime_ait = QLineEdit()

        # --- Tedarikçi / Fiyat / KDV (collapsible panel) ---
        self.btnTedarikci = QPushButton("Tedarikçi ▼")
        self.btnTedarikci.setCheckable(True)
        self.btnTedarikci.setChecked(False)
        self.btnTedarikci.toggled.connect(self._on_extra_toggled)

        self.kimden_geldi = QComboBox()
        self.kimden_geldi.setEditable(True)
        self.yukle_tedarikciler()

        btn_layout_sup = QHBoxLayout()
        self.btn_sup_ekle = QPushButton("+ Ekle")
        self.btn_sup_sil = QPushButton("- Sil")
        self.btn_sup_ekle.clicked.connect(self.tedarikci_ekle)
        self.btn_sup_sil.clicked.connect(self.tedarikci_sil)
        btn_layout_sup.addWidget(self.btn_sup_ekle)
        btn_layout_sup.addWidget(self.btn_sup_sil)
        self.sup_row = QWidget()
        self.sup_row.setLayout(btn_layout_sup)

        self.fiyat = QLineEdit()
        self.fiyat.setPlaceholderText("Birim fiyat (TL)")
        self.fiyat.setValidator(QDoubleValidator(0.0, 1e12, 4, self))

        self.kdv_orani = QComboBox()
        self.kdv_orani.addItems(["(seçiniz)", "%0", "%1", "%10", "%18", "%20"])

        # Paneli tek bir QWidget içine topla (gizlemeyi tek hamlede yapacağız)
        self.extra_panel = QWidget()
        self.extra_panel.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        extra_form = QFormLayout(self.extra_panel)
        extra_form.setContentsMargins(0, 0, 0, 0)
        extra_form.setSpacing(6)
        extra_form.addRow("Kimden Geldi:", self.kimden_geldi)
        extra_form.addRow("", self.sup_row)
        extra_form.addRow("Fiyat (TL):", self.fiyat)
        extra_form.addRow("KDV Oranı:", self.kdv_orani)

        # --- Form alanları ekle ---
        self.form.addRow("Ürün Adı:", self.urun_adi)
        self.form.addRow("Ürün Tipi:", self.urun_tipi)
        self.form.addRow("", self._wrap_layout(btn_layout_tip))
        self.form.addRow("Barkod:", self.barkod)
        self.form.addRow("Miktar:", self.miktar)
        self.form.addRow("Miktar Türü:", self.miktar_turu)
        self.form.addRow("Minimum Seviye:", self.min_seviye)
        self.form.addRow("Kime Ait:", self.kime_ait)
        self.form.addRow(self.btnTedarikci)
        self.form.addRow(self.extra_panel)

        self.root.addLayout(self.form)

        # --- Dialog butonları ---
        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.buttons.accepted.connect(self.kontrol_ve_kapat)
        self.buttons.rejected.connect(self.reject)
        self.root.addWidget(self.buttons)

        # Başlangıç: kapalı
        self._on_extra_toggled(False)

    def _wrap_layout(self, layout: QHBoxLayout) -> QWidget:
        w = QWidget()
        w.setLayout(layout)
        return w

    # ---------- Panel toggle ----------
    def _on_extra_toggled(self, checked: bool):
        # Buton metni
        self.btnTedarikci.setText("Tedarikçi ▲" if checked else "Tedarikçi ▼")
        # Panel görünürlüğü
        self.extra_panel.setVisible(checked)
        # Formu ve pencereyi yeniden hesapla
        if self.layout() is not None:
            self.layout().activate()
        self.adjustSize()
        # Her ihtimale karşı sınırları aç
        self.setMinimumHeight(0)
        self.setMaximumHeight(16777215)

    # ---------- DB yardımcıları ----------
    def _ensure_unique_indexes(self):
        try:
            with sqlite3.connect(DB_PATH, timeout=5) as conn:
                cur = conn.cursor()
                cur.execute("PRAGMA foreign_keys = ON;")
                cur.execute("PRAGMA journal_mode = WAL;")
                cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_urunler_id ON urunler(id)")
                cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_urunler_barkod ON urunler(barkod)")
                cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_urunler_ad ON urunler(urun_adi)")
        except sqlite3.OperationalError:
            log_exception("Benzersiz indeksler oluşturulamadı")
            QMessageBox.warning(
                self, "Uyarı",
                "Tabloda tekrarlı ID/İsim/Barkod kayıtları olabilir. Lütfen tekrar eden kayıtları temizleyin."
            )

    def _ensure_supplier_table(self):
        try:
            with sqlite3.connect(DB_PATH, timeout=5) as conn:
                cur = conn.cursor()
                cur.execute("CREATE TABLE IF NOT EXISTS tedarikciler (ad TEXT PRIMARY KEY)")
        except Exception:
            log_exception("tedarikciler tablosu oluşturulamadı")

    # ---------- Ürün tipi ----------
    def yukle_urun_tipleri(self):
        try:
            with sqlite3.connect(DB_PATH, timeout=5) as conn:
                cur = conn.cursor()
                cur.execute("CREATE TABLE IF NOT EXISTS urun_tipleri (tip TEXT PRIMARY KEY)")
                cur.execute("SELECT tip FROM urun_tipleri ORDER BY tip COLLATE NOCASE")
                tipler = [row[0] for row in cur.fetchall()]
                self.urun_tipi.clear()
                self.urun_tipi.addItems(tipler)
        except Exception:
            log_exception("Ürün tipleri yüklenemedi")
            QMessageBox.critical(self, "Hata", "Ürün tipleri yüklenemedi.")

    def yeni_urun_tipi_ekle(self):
        yeni_tip = self.urun_tipi.currentText().strip()
        if not yeni_tip:
            QMessageBox.warning(self, "Uyarı", "Lütfen geçerli bir ürün tipi girin.")
            return
        try:
            with sqlite3.connect(DB_PATH, timeout=5) as conn:
                cur = conn.cursor()
                cur.execute("INSERT OR IGNORE INTO urun_tipleri (tip) VALUES (?)", (yeni_tip,))
            self.yukle_urun_tipleri()
            self.urun_tipi.setCurrentText(yeni_tip)
        except Exception:
            log_exception("Ürün tipi eklenemedi")
            QMessageBox.critical(self, "Hata", "Ürün tipi eklenemedi.")

    def urun_tipi_sil(self):
        secili_tip = self.urun_tipi.currentText().strip()
        if not secili_tip:
            return
        onay = QMessageBox.question(
            self, "Silme Onayı",
            f"'{secili_tip}' tipini silmek istediğinize emin misiniz?",
            QMessageBox.Yes | QMessageBox.No
        )
        if onay == QMessageBox.Yes:
            try:
                with sqlite3.connect(DB_PATH, timeout=5) as conn:
                    cur = conn.cursor()
                    cur.execute("DELETE FROM urun_tipleri WHERE tip = ?", (secili_tip,))
                self.yukle_urun_tipleri()
            except Exception:
                log_exception("Ürün tipi silinemedi")
                QMessageBox.critical(self, "Hata", "Ürün tipi silinemedi.")

    # ---------- Tedarikçi ----------
    def yukle_tedarikciler(self):
        try:
            with sqlite3.connect(DB_PATH, timeout=5) as conn:
                cur = conn.cursor()
                cur.execute("SELECT ad FROM tedarikciler ORDER BY ad COLLATE NOCASE")
                firmalar = [row[0] for row in cur.fetchall()]
                self.kimden_geldi.clear()
                self.kimden_geldi.addItems(firmalar)
        except Exception:
            log_exception("Tedarikçiler yüklenemedi")

    def tedarikci_ekle(self):
        ad = self.kimden_geldi.currentText().strip()
        if not ad:
            QMessageBox.warning(self, "Uyarı", "Lütfen geçerli bir firma adı girin.")
            return
        try:
            with sqlite3.connect(DB_PATH, timeout=5) as conn:
                cur = conn.cursor()
                cur.execute("INSERT OR IGNORE INTO tedarikciler (ad) VALUES (?)", (ad,))
            self.yukle_tedarikciler()
            self.kimden_geldi.setCurrentText(ad)
        except Exception:
            log_exception("Tedarikçi eklenemedi")
            QMessageBox.critical(self, "Hata", "Tedarikçi eklenemedi.")

    def tedarikci_sil(self):
        ad = self.kimden_geldi.currentText().strip()
        if not ad:
            return
        onay = QMessageBox.question(
            self, "Silme Onayı",
            f"'{ad}' kaydını silmek istediğinize emin misiniz?",
            QMessageBox.Yes | QMessageBox.No
        )
        if onay != QMessageBox.Yes:
            return
        try:
            with sqlite3.connect(DB_PATH, timeout=5) as conn:
                cur = conn.cursor()
                cur.execute("DELETE FROM tedarikciler WHERE ad = ?", (ad,))
            self.yukle_tedarikciler()
        except Exception:
            log_exception("Tedarikçi silinemedi")
            QMessageBox.critical(self, "Hata", "Tedarikçi silinemedi.")

    # ---------- Ürün ekleme akışı ----------
    def _insert_product(self, cursor, urun_id, urun_adi, urun_tipi, barkod, miktar, miktar_turu, min_seviye, kime_ait):
        min_val = 0.0 if (min_seviye is None) else float(min_seviye)
        cursor.execute("""
            INSERT INTO urunler (
                id, urun_adi, urun_tipi, barkod, miktar, miktar_turu,
                minimum_seviye, kime_ait, eklenme_tarihi
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, datetime('now','localtime'))
        """, (
            urun_id, urun_adi, urun_tipi,
            barkod if barkod else None,
            float(miktar or 0.0),
            miktar_turu,
            min_val,
            kime_ait if kime_ait else None
        ))

    def kontrol_ve_kapat(self):
        urun_adi = self.urun_adi.text().strip()
        urun_tipi = self.urun_tipi.currentText().strip()
        barkod = self.barkod.text().strip()
        miktar = self.miktar.text().strip()
        miktar_turu = self.miktar_turu.currentText().strip()
        min_seviye = self.min_seviye.text().strip()
        kime_ait = self.kime_ait.text().strip()

        panel_acik = self.btnTedarikci.isChecked()

        kimden = self.kimden_geldi.currentText().strip() if panel_acik else None
        fiyat_txt = (self.fiyat.text() or "").strip().replace(",", ".") if panel_acik else ""
        kdv_raw = (self.kdv_orani.currentText() or "").strip() if panel_acik else ""

        # --- Panel açıksa zorunluluk kontrolleri ---
        if panel_acik:
            if (not kimden) or (not fiyat_txt) or (not kdv_raw) or (kdv_raw == "(seçiniz)"):
                QMessageBox.warning(
                    self,
                    "Eksik Bilgi",
                    "Bu stoğu bir tedarikçiden almadıysanız, tedarikçi panelini kapatmalısınız."
                )
                return
            # fiyat sayıya dönmeli
            try:
                float(fiyat_txt)
            except Exception:
                QMessageBox.warning(self, "Uyarı", "Fiyat alanına geçerli bir sayı girin (örn: 25,38).")
                return

        # Panel AÇIKSA kıymetleri parse et; kapalıysa None bırak
        fiyat_val = float(fiyat_txt) if (panel_acik and fiyat_txt) else None
        kdv_orani = None
        if panel_acik and kdv_raw.startswith("%"):
            try:
                kdv_orani = int(kdv_raw[1:])
            except Exception:
                kdv_orani = None

        try:
            if not urun_adi:
                raise ValueError("Ürün adı zorunludur.")
            if not urun_tipi:
                raise ValueError("Ürün tipi zorunludur.")
            if not miktar_turu:
                raise ValueError("Miktar türü zorunludur.")
            if miktar and not pozitif_sayi_mi(miktar):
                raise ValueError("Miktar pozitif sayısal bir değer olmalıdır.")
            if min_seviye and not pozitif_sayi_mi(min_seviye):
                raise ValueError("Minimum seviye pozitif sayısal bir değer olmalıdır.")
            if barkod and not barkod.isdigit():
                raise ValueError("Barkod yalnızca rakamlardan oluşmalıdır.")

            with sqlite3.connect(DB_PATH, timeout=5) as conn:
                cur = conn.cursor()
                cur.execute("PRAGMA foreign_keys = ON;")
                cur.execute("PRAGMA journal_mode = WAL;")

                # İsim benzersizliği
                cur.execute("SELECT urun_adi FROM urunler")
                for (existing_name,) in cur.fetchall():
                    if _normalize_name(existing_name) == _normalize_name(urun_adi):
                        raise ValueError("Aynı isimde bir stok bulunmaktadır!")

                # Barkod benzersizliği
                if barkod:
                    cur.execute("SELECT COUNT(*) FROM urunler WHERE barkod = ?", (barkod,))
                    if cur.fetchone()[0] > 0:
                        raise ValueError("Bu barkod başka bir ürünle zaten kayıtlı!")

                urun_id = _generate_unique_id(cur, 1000, 9999)
                baslangic_stok = float(miktar.replace(",", ".")) if miktar else 0.0
                min_seviye_val = float(min_seviye.replace(",", ".")) if min_seviye else 0.0

                # Ürünü 0 stokla aç; başlangıç stok hareketten gelsin
                self._insert_product(
                    cur, urun_id, urun_adi, urun_tipi, barkod,
                    0.0,
                    miktar_turu, min_seviye_val, kime_ait
                )

                if kimden:
                    cur.execute("INSERT OR IGNORE INTO tedarikciler (ad) VALUES (?)", (kimden,))

                conn.commit()

            try:
                if baslangic_stok > 0:
                    extra = {}
                    if kimden:
                        extra["kimden_geldi"] = kimden
                    if fiyat_val is not None:
                        extra["fiyat"] = float(fiyat_val)
                    if kdv_orani is not None:
                        extra["kdv_orani"] = int(kdv_orani)
                    extra["kaynak"] = "yeni_urun"
                    aciklama_json = json.dumps(extra, ensure_ascii=False)

                    stok_hareketi_ekle(
                        urun_id=urun_id,
                        urun_adi=urun_adi,
                        islem_tipi="in",
                        degisim_miktari=baslangic_stok,
                        onceki_miktar=0.0,
                        sonraki_miktar=baslangic_stok,
                        aciklama=aciklama_json
                    )
                else:
                    stok_hareketi_ekle(
                        urun_id=urun_id,
                        urun_adi=urun_adi,
                        islem_tipi="Yeni Kayıt",
                        degisim_miktari=0.0,
                        onceki_miktar=0.0,
                        sonraki_miktar=0.0,
                        aciklama="Yeni stok kartı oluşturuldu"
                    )
            except Exception:
                log_exception("Yeni ürün için hareket kaydı eklenemedi")

            log_info(f"Yeni ürün eklendi | ID: {urun_id} | Adı: {urun_adi} | Tip: {urun_tipi}")
            QMessageBox.information(self, "Başarılı", f"Yeni ürün eklendi:\n{urun_adi}")
            self.accept()

        except ValueError as ve:
            QMessageBox.warning(self, "Uyarı", str(ve))
        except Exception:
            log_exception("Yeni ürün eklenemedi")
            QMessageBox.critical(self, "Hata", "Yeni ürün eklenemedi.")
