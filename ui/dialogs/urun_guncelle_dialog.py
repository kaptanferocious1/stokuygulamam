import sqlite3
import unicodedata
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QFormLayout, QLineEdit, QComboBox,
    QDialogButtonBox, QMessageBox
)
from core.utils.config import DB_PATH
from core.utils.logger import log_info, log_error, log_exception
from core.services.hareket_service import stok_hareketi_ekle


# -----------------------------
# Yardımcılar
# -----------------------------
def _to_float_or_none(txt: str):
    """Virgül/nokta desteğiyle sayıya çevir; boşsa None döndür."""
    if txt is None:
        return None
    s = txt.strip().replace(",", ".")
    if s == "":
        return None
    return float(s)


def _normalize_name(s: str) -> str:
    """
    Unicode/Türkçe güvenli isim normalize:
    - NFKC normalize
    - casefold (küçük-büyük, aksan vs.)
    - birleşik nokta (U+0307) temizle
    - Türkçe 'ı' → 'i'
    - fazla boşlukları tek boşluğa indir
    """
    if s is None:
        s = ""
    s = unicodedata.normalize("NFKC", s)
    s = s.casefold()
    s = s.replace("\u0131", "i")  # dotless i -> i
    s = s.replace("\u0307", "")   # combining dot above kaldır
    s = " ".join(s.split())
    return s


# -----------------------------
# Dialog
# -----------------------------
class UrunGuncelleDialog(QDialog):
    def __init__(self, urun_id):
        super().__init__()
        self.setWindowTitle("Ürün Güncelle")
        self.setFixedWidth(380)
        self.urun_id = int(urun_id)

        self.layout = QVBoxLayout()
        form = QFormLayout()

        self.urun_adi = QLineEdit()
        self.urun_tipi = QComboBox()
        self.urun_tipi.setEditable(True)
        self.barkod = QLineEdit()
        self.miktar = QLineEdit()
        self.miktar_turu = QComboBox()
        self.miktar_turu.addItems(["LT", "ML", "KG", "ADET"])  # ana uygulama ile uyumlu
        self.min_seviye = QLineEdit()
        self.kime_ait = QLineEdit()

        form.addRow("Ürün Adı:", self.urun_adi)
        form.addRow("Ürün Tipi:", self.urun_tipi)
        form.addRow("Barkod:", self.barkod)
        form.addRow("Miktar:", self.miktar)
        form.addRow("Miktar Türü:", self.miktar_turu)
        form.addRow("Minimum Seviye:", self.min_seviye)
        form.addRow("Kime Ait:", self.kime_ait)

        self.layout.addLayout(form)

        self.buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        self.buttons.accepted.connect(self.kaydet)
        self.buttons.rejected.connect(self.reject)
        self.layout.addWidget(self.buttons)

        self.setLayout(self.layout)
        self.verileri_yukle()

    # -----------------------------
    # Yükleme
    # -----------------------------
    def verileri_yukle(self):
        try:
            with sqlite3.connect(DB_PATH, timeout=5) as conn:
                cur = conn.cursor()
                cur.execute("PRAGMA foreign_keys = ON;")
                cur.execute("PRAGMA journal_mode = WAL;")
                cur.execute("PRAGMA busy_timeout = 5000;")

                # Ürün tipleri
                tipler = []
                try:
                    cur.execute("CREATE TABLE IF NOT EXISTS urun_tipleri (tip TEXT PRIMARY KEY)")
                    cur.execute("SELECT tip FROM urun_tipleri")
                    tipler = [row[0] for row in cur.fetchall()]
                except Exception:
                    log_error("Ürün tipleri okunamadı.")

                self.urun_tipi.clear()
                self.urun_tipi.addItems(tipler)

                # Ürün verileri
                cur.execute(
                    """
                    SELECT urun_adi, urun_tipi, barkod, miktar,
                           miktar_turu, minimum_seviye AS min_seviye, kime_ait
                      FROM urunler
                     WHERE id = ?
                    """,
                    (self.urun_id,),
                )
                veri = cur.fetchone()

            if veri:
                self.urun_adi.setText(veri[0] or "")
                self.urun_tipi.setCurrentText(veri[1] or "")
                self.barkod.setText(veri[2] if veri[2] else "")
                self.miktar.setText(str(veri[3]) if veri[3] is not None else "")
                self.miktar_turu.setCurrentText(veri[4] or "ADET")
                self.min_seviye.setText(str(veri[5]) if veri[5] is not None else "")
                self.kime_ait.setText(veri[6] if veri[6] else "")

        except Exception as e:
            log_error(f"Ürün bilgileri yüklenemedi | ID: {self.urun_id} | Hata: {e}")
            QMessageBox.critical(self, "Hata", f"Veri yükleme hatası:\n{e}")
            self.reject()

    # -----------------------------
    # Kaydet
    # -----------------------------
    def kaydet(self):
        try:
            urun_adi = self.urun_adi.text().strip()
            urun_tipi = self.urun_tipi.currentText().strip()
            barkod = (self.barkod.text() or "").strip()
            miktar_text = (self.miktar.text() or "").strip()
            miktar_turu = self.miktar_turu.currentText().strip()
            min_seviye_text = (self.min_seviye.text() or "").strip()
            kime_ait = (self.kime_ait.text() or "").strip()

            # Temel doğrulamalar
            if not urun_adi:
                raise ValueError("Ürün adı boş olamaz.")
            if barkod and not barkod.isdigit():
                raise ValueError("Barkod sadece rakamlardan oluşmalı.")
            # Virgül destekli sayısal kontrol
            if miktar_text and _to_float_or_none(miktar_text) is None:
                raise ValueError("Miktar geçersiz.")
            if min_seviye_text and _to_float_or_none(min_seviye_text) is None:
                raise ValueError("Minimum seviye geçersiz.")

            with sqlite3.connect(DB_PATH, timeout=5) as conn:
                cur = conn.cursor()
                cur.execute("PRAGMA foreign_keys = ON;")
                cur.execute("PRAGMA journal_mode = WAL;")
                cur.execute("PRAGMA busy_timeout = 5000;")

                # Eski miktarı/ismi çek
                cur.execute(
                    "SELECT urun_adi, miktar, miktar_turu, minimum_seviye FROM urunler WHERE id = ?",
                    (self.urun_id,),
                )
                old_row = cur.fetchone()
                if not old_row:
                    raise RuntimeError("Ürün bulunamadı.")
                old_urun_adi = old_row[0] or urun_adi
                old_miktar = float(old_row[1]) if old_row[1] is not None else 0.0
                old_miktar_turu = old_row[2]
                old_min_seviye = old_row[3]

                # -- İSİM BENZERSİZLİĞİ --
                # birebir
                cur.execute(
                    "SELECT COUNT(*) FROM urunler WHERE id <> ? AND urun_adi = ?",
                    (self.urun_id, urun_adi),
                )
                if cur.fetchone()[0] > 0:
                    raise ValueError("Aynı isimde başka bir stok var.")
                # normalize
                target_norm = _normalize_name(urun_adi)
                cur.execute("SELECT urun_adi FROM urunler WHERE id <> ?", (self.urun_id,))
                for (existing_name,) in cur.fetchall():
                    if _normalize_name(existing_name) == target_norm:
                        raise ValueError("Aynı isimde başka bir stok var.")

                # -- BARKOD BENZERSİZLİĞİ --
                if barkod:
                    cur.execute(
                        "SELECT COUNT(*) FROM urunler WHERE id <> ? AND barkod = ?",
                        (self.urun_id, barkod),
                    )
                    if cur.fetchone()[0] > 0:
                        raise ValueError("Bu barkod başka bir üründe zaten kayıtlı.")

                # Yeni sayısal değerler (boşsa ESKİSİ korunur)
                new_miktar = _to_float_or_none(miktar_text)
                if new_miktar is None:
                    new_miktar = old_miktar
                new_min = _to_float_or_none(min_seviye_text)
                if new_min is None:
                    new_min = old_min_seviye

                # Miktar türü boş veya yoksa eskisini koru
                if not miktar_turu:
                    miktar_turu = old_miktar_turu or "ADET"

                # Güncelle
                cur.execute(
                    """
                    UPDATE urunler
                       SET urun_adi = ?, urun_tipi = ?, barkod = ?,
                           miktar = ?, miktar_turu = ?, minimum_seviye = ?, kime_ait = ?
                     WHERE id = ?
                    """,
                    (
                        urun_adi,
                        urun_tipi,
                        barkod if barkod else None,
                        float(new_miktar),
                        miktar_turu,
                        float(new_min),
                        kime_ait if kime_ait else None,
                        self.urun_id,
                    ),
                )
                if cur.rowcount != 1:
                    raise RuntimeError("Ürün güncellenemedi.")

                conn.commit()

            # Miktar değiştiyse hareket kaydı
            degisim = float(new_miktar) - old_miktar
            if abs(degisim) > 1e-9:
                try:
                    stok_hareketi_ekle(
                        urun_id=self.urun_id,
                        urun_adi=urun_adi or old_urun_adi,
                        islem_tipi="Güncelleme",
                        degisim_miktari=degisim,
                        onceki_miktar=old_miktar,
                        sonraki_miktar=float(new_miktar),
                        aciklama="Ürün kartı güncellendi",
                    )
                except Exception:
                    # Hareket kaydı düşmezse ana işlem yine de başarılı
                    log_exception("Güncelleme sonrası hareket kaydı eklenemedi")

            log_info(f"Ürün güncellendi | ID: {self.urun_id} | Adı: {urun_adi}")
            QMessageBox.information(self, "Başarılı", "Ürün başarıyla güncellendi.")
            self.accept()

        except ValueError as ve:
            QMessageBox.warning(self, "Uyarı", str(ve))
        except sqlite3.IntegrityError as ie:
            # UNIQUE kısıtlarını daha okunur hale çevir
            msg = str(ie)
            if "urun_adi" in msg or "ux_urunler_ad" in msg or "ux_urunler_ad_nocase" in msg:
                QMessageBox.warning(self, "Uyarı", "Aynı isimde başka bir stok var.")
            elif "barkod" in msg or "ux_urunler_barkod" in msg:
                QMessageBox.warning(self, "Uyarı", "Bu barkod başka bir üründe zaten kayıtlı.")
            else:
                QMessageBox.warning(self, "Uyarı", "Benzersizlik kısıtına takıldı.")
            log_error(f"IntegrityError | ID: {self.urun_id} | {ie}")
        except sqlite3.OperationalError as oe:
            # database is locked vb. için okunur mesaj
            if "database is locked" in str(oe).lower():
                QMessageBox.warning(self, "Uyarı", "Veritabanı meşgul. Lütfen birkaç saniye sonra tekrar deneyin.")
            else:
                QMessageBox.critical(self, "Hata", f"Veritabanı hatası: {oe}")
            log_error(f"OperationalError | ID: {self.urun_id} | {oe}")
        except Exception:
            log_exception(f"Ürün güncellenemedi | ID: {self.urun_id}")
            QMessageBox.critical(self, "Hata", "Güncelleme sırasında beklenmeyen bir hata oluştu.")
