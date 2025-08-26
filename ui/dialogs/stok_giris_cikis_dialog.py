from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QLabel, QLineEdit, QComboBox,
    QDialogButtonBox, QMessageBox, QFormLayout, QPushButton, QHBoxLayout,
    QWidget, QLayout, QSizePolicy
)
from PyQt5.QtGui import QDoubleValidator
from PyQt5.QtCore import Qt, QSettings
import sqlite3, json, uuid
from core.utils.config import DB_PATH
from core.utils.logger import log_info, log_error
from core.services.hareket_service import stok_hareketi_ekle_tx  # transaction içi kayıt
from core.services.hareket_undo_service import geri_al_hareket

# Hassasiyet / gösterim ayarları
PREC_DECIMALS = 16
PREC_MIN = 0.0
PREC_MAX = 1e12

def fmt_qty(q: float) -> str:
    try:
        s = f"{float(q):.{PREC_DECIMALS}f}".rstrip("0").rstrip(".")
        return s if s else "0"
    except Exception:
        return str(q)

URUN_TABLO = "urunler"
URUN_AD_KOLON = "urun_adi"
URUN_STOK_KOLON = "miktar"

def _is_adet(unit: str) -> bool:
    u = (unit or "").strip().lower()
    return u in ("adet", "ad", "ad.", "sayim", "sayım")


class StokHareketDialog(QDialog):
    SETTINGS_SCOPE = ("YourCompany", "StokUygulamam")

    def __init__(self, urun_id: int, urun_adi: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Stok Giriş / Çıkış")
        self.setFixedWidth(460)
        self.urun_id = int(urun_id)
        self.urun_adi = urun_adi
        self._ref_no = str(uuid.uuid4())

        self._ensure_supplier_table()

        layout = QVBoxLayout(self)
        self.form = QFormLayout()
        # İçerik değişince diyalog hem büyüyüp hem KÜÇÜLEBİLSİN
        self.form.setSizeConstraint(QLayout.SetFixedSize)

        # Ürün etiketi
        self.lbl_urun = QLabel(f"Ürün: {urun_adi}")
        self.lbl_urun.setTextInteractionFlags(Qt.TextSelectableByMouse)

        # İşlem türü
        self.tur_secimi = QComboBox()
        self.tur_secimi.addItems(["GİRİŞ (Stok Artır)", "ÇIKIŞ (Stok Azalt)"])
        # Son seçim hafızası
        settings = QSettings(*self.SETTINGS_SCOPE)
        last_op = settings.value("stok_dialog/last_op", "GİRİŞ", type=str)
        if last_op.upper().startswith("Ç"):
            self.tur_secimi.setCurrentIndex(1)

        # Miktar
        self.miktar_input = QLineEdit()
        self.miktar_input.setPlaceholderText("Miktar girin (örn: 50 veya 0,00123)")
        validator = QDoubleValidator(PREC_MIN, PREC_MAX, PREC_DECIMALS, self)
        validator.setNotation(QDoubleValidator.StandardNotation)
        self.miktar_input.setValidator(validator)

        # --- Tedarikçi / Fiyat / KDV (Yeni Ürün Ekle ile aynı desen) ---
        self.btnTedarikci = QPushButton("Tedarikçi ▼")
        self.btnTedarikci.setCheckable(True)
        self.btnTedarikci.setChecked(False)
        self.btnTedarikci.toggled.connect(self._on_extra_toggled)

        # Kimden Geldi (combo + ekle/sil)
        self.kimden_combo = QComboBox()
        self.kimden_combo.setEditable(True)
        self._load_suppliers()

        sup_row_layout = QHBoxLayout()
        self.btn_sup_add = QPushButton("+ Ekle")
        self.btn_sup_del = QPushButton("- Sil")
        self.btn_sup_add.clicked.connect(self._supplier_add)
        self.btn_sup_del.clicked.connect(self._supplier_del)
        sup_row_layout.addWidget(self.btn_sup_add)
        sup_row_layout.addWidget(self.btn_sup_del)
        # Layout'u gizlenebilir bir QWidget içine sar
        self.sup_row = QWidget()
        self.sup_row.setLayout(sup_row_layout)

        self.fiyat_input = QLineEdit()
        self.fiyat_input.setPlaceholderText("Birim fiyat (TL)")
        fiyat_val = QDoubleValidator(0.0, 1e12, 4, self)
        fiyat_val.setNotation(QDoubleValidator.StandardNotation)
        self.fiyat_input.setValidator(fiyat_val)

        self.kdv_box = QComboBox()
        self.kdv_box.addItems(["(seçiniz)", "%0", "%1", "%10", "%18", "%20"])

        # Paneli tek bir QWidget içine topla (tek hamlede show/hide)
        self.extra_panel = QWidget()
        self.extra_panel.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        extra_form = QFormLayout(self.extra_panel)
        extra_form.setContentsMargins(0, 0, 0, 0)
        extra_form.setSpacing(6)
        extra_form.addRow("Kimden Geldi:", self.kimden_combo)
        extra_form.addRow("", self.sup_row)
        extra_form.addRow("Fiyat (TL):", self.fiyat_input)
        extra_form.addRow("KDV Oranı:", self.kdv_box)

        # --- Form alanları
        self.form.addRow(self.lbl_urun)
        self.form.addRow("İşlem Türü:", self.tur_secimi)
        self.form.addRow("Miktar:", self.miktar_input)
        self.form.addRow(self.btnTedarikci)
        self.form.addRow(self.extra_panel)

        layout.addLayout(self.form)

        # --- Butonlar
        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.btn_undo = QPushButton("Son İşlemi Geri Al")
        self.buttons.addButton(self.btn_undo, QDialogButtonBox.ActionRole)

        self.buttons.accepted.connect(self.islem_yap)
        self.buttons.rejected.connect(self.reject)
        self.btn_undo.clicked.connect(self.geri_al_son_islem)
        layout.addWidget(self.buttons)

        ok = self.buttons.button(QDialogButtonBox.Ok)
        ok.setDefault(True)
        ok.setAutoDefault(True)

        # Başlangıç durumu
        self._on_extra_toggled(False)
        self.tur_secimi.currentIndexChanged.connect(self._on_type_changed)
        self._on_type_changed(self.tur_secimi.currentIndex())

    # ---------- Collapsible toggle (Yeni Ürün Ekle ile aynı) ----------
    def _on_extra_toggled(self, checked: bool):
        self.btnTedarikci.setText("Tedarikçi ▲" if checked else "Tedarikçi ▼")
        self.extra_panel.setVisible(checked)

        # Formu ve pencereyi yeniden hesapla
        if self.layout() is not None:
            self.layout().activate()
        self.adjustSize()
        self.setMinimumHeight(0)
        self.setMaximumHeight(16777215)

    # ---------- Tür değişim davranışı ----------
    def _on_type_changed(self, _index):
        is_giris = (self.tur_secimi.currentIndex() == 0)
        if not is_giris:
            # ÇIKIŞ: butonu ve paneli tamamen gizle (Yeni Ürün Ekle’de bu alan yokmuş gibi)
            self.btnTedarikci.setChecked(False)
            self.btnTedarikci.setVisible(False)
            self.extra_panel.setVisible(False)
        else:
            # GİRİŞ: buton görünsün, panel başlangıçta kapalı
            self.btnTedarikci.setVisible(True)
            # panel açık/kapalı durumu butonun checked’ına göre zaten yönetiliyor
        # Boyut ayarı
        if self.layout() is not None:
            self.layout().activate()
        self.adjustSize()

    def showEvent(self, ev):
        super().showEvent(ev)
        self.miktar_input.setFocus()

    # ---------- Tedarikçi yönetimi ----------
    def _ensure_supplier_table(self):
        try:
            with sqlite3.connect(DB_PATH, timeout=5) as conn:
                cur = conn.cursor()
                cur.execute("CREATE TABLE IF NOT EXISTS tedarikciler (ad TEXT PRIMARY KEY)")
        except Exception:
            log_error("tedarikciler tablosu oluşturulamadı")

    def _load_suppliers(self):
        try:
            with sqlite3.connect(DB_PATH, timeout=5) as conn:
                cur = conn.cursor()
                cur.execute("SELECT ad FROM tedarikciler ORDER BY ad COLLATE NOCASE")
                items = [r[0] for r in cur.fetchall()]
                self.kimden_combo.clear()
                self.kimden_combo.addItems(items)
        except Exception:
            log_error("Tedarikçi listesi yüklenemedi")

    def _supplier_add(self):
        name = self.kimden_combo.currentText().strip()
        if not name:
            QMessageBox.warning(self, "Uyarı", "Lütfen geçerli bir firma adı girin.")
            return
        try:
            with sqlite3.connect(DB_PATH, timeout=5) as conn:
                cur = conn.cursor()
                cur.execute("INSERT OR IGNORE INTO tedarikciler (ad) VALUES (?)", (name,))
            self._load_suppliers()
            self.kimden_combo.setCurrentText(name)
        except Exception:
            log_error("Tedarikçi eklenemedi")
            QMessageBox.critical(self, "Hata", "Tedarikçi eklenemedi.")

    def _supplier_del(self):
        name = self.kimden_combo.currentText().strip()
        if not name:
            return
        if QMessageBox.question(
            self, "Silme Onayı",
            f"'{name}' kaydını silmek istediğinize emin misiniz?",
            QMessageBox.Yes | QMessageBox.No
        ) != QMessageBox.Yes:
            return
        try:
            with sqlite3.connect(DB_PATH, timeout=5) as conn:
                cur = conn.cursor()
                cur.execute("DELETE FROM tedarikciler WHERE ad = ?", (name,))
            self._load_suppliers()
        except Exception:
            log_error("Tedarikçi silinemedi")
            QMessageBox.critical(self, "Hata", "Tedarikçi silinemedi.")

    # ---------- DB yardımcıları ----------
    def _fetch_current_row(self, cur):
        cur.execute(
            f"SELECT {URUN_STOK_KOLON}, miktar_turu, minimum_seviye FROM {URUN_TABLO} WHERE id = ?",
            (self.urun_id,)
        )
        row = cur.fetchone()
        if not row:
            raise Exception("Ürün bulunamadı.")
        mevcut = float(row[0] or 0.0)
        unit = row[1] or ""
        min_seviye = float(row[2] or 0.0)
        return mevcut, unit, min_seviye

    def _set_busy(self, busy: bool):
        ok = self.buttons.button(QDialogButtonBox.Ok)
        cancel = self.buttons.button(QDialogButtonBox.Cancel)
        ok.setEnabled(not busy)
        cancel.setEnabled(not busy)
        self.btn_undo.setEnabled(not busy)

    # ---------- İşlem ----------
    def islem_yap(self):
        miktar_text = (self.miktar_input.text() or "").strip().replace(",", ".")
        try:
            miktar = float(miktar_text)
        except ValueError:
            QMessageBox.warning(self, "Geçersiz", "Lütfen geçerli bir sayı girin.")
            return

        if miktar <= 0:
            QMessageBox.warning(self, "Geçersiz", "Miktar 0'dan büyük olmalı.")
            return

        tur = self.tur_secimi.currentText()
        is_giris = ("GİRİŞ" in tur)

        # Detay paneli açıksa ZORUNLU alanlar (Yeni Ürün Ekle ile aynı zorunluluk)
        kimden = None
        fiyat_val = None
        kdv_orani = None

        if is_giris and self.btnTedarikci.isChecked():
            kimden = self.kimden_combo.currentText().strip()
            fiyat_txt = (self.fiyat_input.text() or "").strip().replace(",", ".")
            kdv_raw = (self.kdv_box.currentText() or "").strip()

            if (not kimden) or (not fiyat_txt) or (not kdv_raw) or (kdv_raw == "(seçiniz)"):
                QMessageBox.warning(
                    self,
                    "Eksik Bilgi",
                    "Bu stoğu bir tedarikçiden almadıysanız, tedarikçi panelini kapatmalısınız."
                )
                return

            try:
                fiyat_val = float(fiyat_txt)
            except ValueError:
                QMessageBox.warning(self, "Geçersiz", "Fiyat alanına geçerli bir sayı girin (örn: 25,38).")
                return

            if kdv_raw.startswith("%"):
                try:
                    kdv_orani = int(kdv_raw[1:])
                except Exception:
                    QMessageBox.warning(self, "Geçersiz", "KDV oranını listeden seçin.")
                    return
            else:
                QMessageBox.warning(self, "Geçersiz", "KDV oranını listeden seçin.")
                return

        conn = None
        cur = None
        try:
            self._set_busy(True)

            conn = sqlite3.connect(DB_PATH, timeout=5, isolation_level=None)
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            cur.execute("PRAGMA foreign_keys = ON;")
            cur.execute("BEGIN IMMEDIATE")

            mevcut, unit, min_seviye = self._fetch_current_row(cur)

            if _is_adet(unit) and abs(miktar - int(miktar)) > 1e-9:
                raise Exception("Bu ürün 'ADET' türünde; küsüratlı miktar giremezsiniz.")

            if not is_giris:
                islem_tipi_code = "out"
                if miktar > mevcut + 1e-12:
                    raise Exception("Çıkış miktarı mevcut stoktan büyük olamaz.")
                yeni = mevcut - miktar
                if yeni < min_seviye - 1e-12:
                    yanit = QMessageBox.question(
                        self,
                        "Minimum Stok Uyarısı",
                        f"İşlem sonrası stok {fmt_qty(yeni)} olacak ve minimum seviye ({fmt_qty(min_seviye)}) altına düşecek.\n"
                        "Devam etmek istiyor musunuz?",
                        QMessageBox.Yes | QMessageBox.No,
                        QMessageBox.No
                    )
                    if yanit != QMessageBox.Yes:
                        conn.rollback()
                        self._set_busy(False)
                        return
                degisim = miktar
            else:
                islem_tipi_code = "in"
                yeni = mevcut + miktar
                degisim = miktar

            # Kimden geldiyse listeye kaydet
            if is_giris and self.btnTedarikci.isChecked() and kimden:
                cur.execute("INSERT OR IGNORE INTO tedarikciler (ad) VALUES (?)", (kimden,))

            ref_no = self._ref_no

            extra = {}
            if is_giris and self.btnTedarikci.isChecked():
                if kimden:
                    extra["kimden_geldi"] = kimden
                if fiyat_val is not None:
                    extra["fiyat"] = float(fiyat_val)
                if kdv_orani is not None:
                    extra["kdv_orani"] = int(kdv_orani)
            aciklama_json = json.dumps(extra, ensure_ascii=False) if extra else None

            stok_hareketi_ekle_tx(
                cur=cur,
                urun_id=self.urun_id,
                urun_adi=self.urun_adi,
                islem_tipi=islem_tipi_code,
                degisim_miktari=degisim,
                onceki_miktar=mevcut,
                sonraki_miktar=yeni,
                aciklama=aciklama_json,
                baglantili_islem_id=ref_no,
            )

            conn.commit()

            settings = QSettings(*self.SETTINGS_SCOPE)
            settings.setValue("stok_dialog/last_op", "ÇIKIŞ" if not is_giris else "GİRİŞ")

            QMessageBox.information(
                self,
                "Başarılı",
                f"Stok {'artırıldı' if is_giris else 'azaltıldı'}.\n"
                f"Miktar: {fmt_qty(degisim)}\n"
                f"Önceki: {fmt_qty(mevcut)} → Sonraki: {fmt_qty(yeni)}"
            )
            self.accept()

        except Exception as e:
            if conn:
                try: conn.rollback()
                except Exception: pass
            log_error(f"Stok Giriş/Çıkış başarısız | Ürün ID: {self.urun_id} | Hata: {e}")
            QMessageBox.critical(self, "Hata", f"İşlem başarısız:\n{e}")
        finally:
            self._set_busy(False)
            if cur:
                try: cur.close()
                except Exception: pass
            if conn:
                try: conn.close()
                except Exception: pass

    # ---------- Undo (SOFT) ----------
    def geri_al_son_islem(self):
        yanit = QMessageBox.question(
            self,
            "Son İşlemi Geri Al",
            "Bu ürün için son stok hareketi geri alınacak ve hareket geçmişine işlenecek.\nDevam edilsin mi?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        if yanit != QMessageBox.Yes:
            return

        try:
            with sqlite3.connect(DB_PATH, timeout=5) as conn:
                cur = conn.cursor()
                cur.execute("PRAGMA foreign_keys = ON;")
                row = cur.execute(
                    """
                    SELECT id FROM stok_hareketleri
                    WHERE urun_id = ?
                    ORDER BY id DESC LIMIT 1
                    """,
                    (self.urun_id,)
                ).fetchone()

            if not row:
                QMessageBox.information(self, "Bilgi", "Bu ürün için henüz stok hareketi yok.")
                return

            last_id = row[0]
            basarili, mesaj = geri_al_hareket(last_id)
            if basarili:
                QMessageBox.information(self, "Geri Alındı", mesaj)
            else:
                QMessageBox.warning(self, "İşlem Başarısız", mesaj)

        except Exception as e:
            log_error(f"Geri alma hatası | Ürün ID: {self.urun_id} | Hata: {e}")
            QMessageBox.critical(self, "Hata", f"Undo işlemi başarısız:\n{e}")
