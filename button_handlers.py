import traceback
import json
import sqlite3
from PyQt5.QtWidgets import QMessageBox, QDialog
from ui.dialogs.urun_ekle_dialog import UrunEkleDialog
from ui.dialogs.urun_guncelle_dialog import UrunGuncelleDialog
from ui.dialogs.urun_sil_dialog import UrunSilDialog
from ui.dialogs.stok_giris_cikis_dialog import StokHareketDialog
from ui.dialogs.uretim_baslat_dialog import UretimBaslatDialog
from ui.dialogs.stok_hareketleri_goruntule import StokHareketleriDialog
from core.utils.logger import log_info, log_exception
from core.utils.config import DB_PATH  # Şimdilik dursun; ihtiyaç olmazsa kaldırırız

# Opsiyonel yardımcı (varsa)
try:
    from core.services.hareket_service import stok_hareketi_ekle_tx as _stok_hareketi_ekle_tx
except Exception:
    _stok_hareketi_ekle_tx = None


def _get_selected_id_and_name(self, require_selection=True):
    """Tabloda seçili satırdan ID ve ürün adını güvenle döndürür."""
    row = self.table.currentRow()
    if row == -1:
        if require_selection:
            QMessageBox.warning(self, "Uyarı", "Lütfen listeden bir ürün seçin.")
        return None, None

    id_item = self.table.item(row, 0)
    name_item = self.table.item(row, 1)
    if id_item is None or name_item is None:
        if require_selection:
            QMessageBox.warning(self, "Uyarı", "Geçersiz satır seçimi.")
        return None, None

    try:
        return int(id_item.text()), name_item.text()
    except ValueError:
        return None, None


def _run_dialog(self, dialog_class, *args, refresh=True, log_msg=None, **kwargs):
    """Dialog açar, Accepted olursa tabloyu yeniler ve log yazar."""
    try:
        dialog = dialog_class(*args, **kwargs)
        result = dialog.exec_()
        if result == QDialog.Accepted:
            if log_msg:
                log_info(log_msg)
            if refresh and hasattr(self, "verileri_yukle"):
                self.verileri_yukle()
    except Exception as e:
        log_exception(f"{dialog_class.__name__} penceresi açılırken hata: {e}")
        QMessageBox.critical(self, "Hata", f"{dialog_class.__name__} penceresi açılamadı:\n{e}")


def stok_hareketleri_goster_handler(self):
    urun_id, urun_adi = _get_selected_id_and_name(self)
    if urun_id is None:
        return
    _run_dialog(self, StokHareketleriDialog, urun_id, urun_adi, refresh=False,
                log_msg=f"Hareket geçmişi açıldı | Ürün ID: {urun_id}")


def yeni_urun_ekle_handler(self):
    _run_dialog(self, UrunEkleDialog,
                log_msg="Yeni ürün eklendi (dialog onaylandı).")


# ---- ÜRÜN GÜNCELLE → AUDIT LOG (yalnızca değişen alanlar) -------------------

_FIELDS_TO_TRACK = [
    "urun_adi",
    "urun_tipi",
    "barkod",
    "miktar_turu",
    "minimum_seviye",
    "kime_ait",
]

def _fetch_urun_row(cur, urun_id):
    cur.execute("""
        SELECT
            id, urun_adi, urun_tipi, barkod, miktar,
            miktar_turu, minimum_seviye, kime_ait, eklenme_tarihi
        FROM urunler
        WHERE id = ?
    """, (urun_id,))
    r = cur.fetchone()
    if not r:
        return None
    keys = ["id", "urun_adi", "urun_tipi", "barkod", "miktar",
            "miktar_turu", "minimum_seviye", "kime_ait", "eklenme_tarihi"]
    return dict(zip(keys, r))

def _to_normal_form(val):
    if val is None:
        return None
    if isinstance(val, str):
        s = val.strip()
        if s == "":
            return None
        try:
            f = float(s.replace(",", "."))
            return int(f) if f.is_integer() else f
        except Exception:
            return s
    if isinstance(val, (int, float)):
        try:
            f = float(val)
            return int(f) if f.is_integer() else f
        except Exception:
            return val
    return val

def _diff_rows(old_row: dict, new_row: dict) -> list:
    changes = []
    for k in _FIELDS_TO_TRACK:
        o = _to_normal_form(old_row.get(k))
        n = _to_normal_form(new_row.get(k))
        if o != n:
            changes.append({"field": k, "old": old_row.get(k), "new": new_row.get(k)})
    return changes

def _ensure_audit_table(cur):
    cur.execute("""
        CREATE TABLE IF NOT EXISTS urun_guncelleme_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            urun_id INTEGER NOT NULL,
            olusturma_zamani TEXT NOT NULL DEFAULT (datetime('now','localtime')),
            aciklama TEXT
        )
    """)

def _insert_update_audit(cur, urun_id: int, changes: list) -> bool:
    """
    Tek kayıt: stoktan bağımsız audit tablosuna yaz.
    """
    try:
        _ensure_audit_table(cur)
        aciklama = json.dumps({"changes": changes, "kaynak": "urun_guncelle"}, ensure_ascii=False)
        cur.execute("""
            INSERT INTO urun_guncelleme_log (urun_id, aciklama)
            VALUES (?, ?)
        """, (urun_id, aciklama))
        return True
    except Exception as e:
        log_exception(f"UPDATE audit INSERT hatası: {e}")
        return False

# --- MİKTAR DELTA VARSA OTOMATİK HAREKET (adj+/adj-) YAZ ---------------------

def _insert_qty_adjustment(cur, urun_id: int, delta, reason: str = None):
    """
    delta > 0 => adj+
    delta < 0 => adj-
    delta == 0 => hareket yazma
    """
    try:
        if delta is None:
            return
        try:
            delta = float(delta)
        except Exception:
            return

        if abs(delta) <= 0.0:
            return

        hareket_turu = 'adj+' if delta > 0 else 'adj-'
        miktar = abs(delta)

        # stok_hareketleri CHECK kısıtınız: ('in','out','prod_in','prod_out','adj+','adj-')
        cur.execute("""
            INSERT INTO stok_hareketleri
                (urun_id, hareket_turu, miktar, aciklama, reverted)
            VALUES (?, ?, ?, ?, 0)
        """, (urun_id, hareket_turu, miktar, reason or 'Güncelleme ile miktar farkı (otomatik)'))
    except Exception as e:
        log_exception(f"UPDATE hareket INSERT hatası: {e}\n{traceback.format_exc()}")
        raise


def urun_guncelle_handler(self):
    urun_id, _ = _get_selected_id_and_name(self)
    if urun_id is None:
        return

    try:
        # 1) Önce mevcut ürünü çek
        with sqlite3.connect(DB_PATH) as conn:
            cur = conn.cursor()
            eski = _fetch_urun_row(cur, urun_id)
            if not eski:
                QMessageBox.warning(self, "Uyarı", "Ürün bulunamadı.")
                return

        # 2) Güncelleme dialogu
        dialog = UrunGuncelleDialog(urun_id)
        result = dialog.exec_()
        if result != QDialog.Accepted:
            return  # kullanıcı vazgeçti

        # 3) Sonra ürünü tekrar çek ve sadece değişen alanları yaz
        with sqlite3.connect(DB_PATH) as conn:
            conn.isolation_level = None
            cur = conn.cursor()
            cur.execute("BEGIN IMMEDIATE")
            yeni = _fetch_urun_row(cur, urun_id)
            if not yeni:
                conn.rollback()
                QMessageBox.warning(self, "Uyarı", "Güncellemeden sonra ürün bulunamadı.")
                return

            # --- miktar delta kontrolü ve gerekirse adj+/adj- ekle ---
            try:
                eski_miktar = _to_normal_form(eski.get("miktar"))
                yeni_miktar = _to_normal_form(yeni.get("miktar"))

                # Adetli ürünlerde ondalık sızmasın
                miktar_turu = str(yeni.get("miktar_turu") or "").lower()
                if miktar_turu in ("adet", "pcs", "piece"):
                    if isinstance(eski_miktar, float) and eski_miktar.is_integer():
                        eski_miktar = int(eski_miktar)
                    if isinstance(yeni_miktar, float) and yeni_miktar.is_integer():
                        yeni_miktar = int(yeni_miktar)

                delta = None
                if eski_miktar is not None and yeni_miktar is not None:
                    delta = yeni_miktar - eski_miktar

                if delta and abs(delta) > 0:
                    _insert_qty_adjustment(cur, urun_id, delta,
                                           reason="Ürün güncelleme ekranında miktar değişti")

            except Exception as _e:
                conn.rollback()
                log_exception(f"Miktar delta/adj yazma hatası: {_e}")
                QMessageBox.critical(self, "Hata", f"Miktar hareketi yazılamadı:\n{_e}")
                return
            # --- miktar hareketi yazma kısmı bitti ---

            changes = _diff_rows(eski, yeni)

            if not changes:
                conn.commit()
                log_info(f"Ürün güncellendi ama alan değişikliği tespit edilmedi | ID: {urun_id}")
            else:
                ok = _insert_update_audit(cur, urun_id, changes)
                if not ok:
                    conn.rollback()
                    QMessageBox.critical(self, "Hata", "Ürün güncellemesi hareket kaydı eklenemedi.")
                    return
                conn.commit()
                log_info(f"Ürün güncellemesi LOG yazıldı | ID: {urun_id} | {len(changes)} alan")

    except Exception as e:
        log_exception(f"UrunGuncelleDialog / update audit log hatası: {e}")
        QMessageBox.critical(self, "Hata", f"Ürün güncellemesi kaydı eklenemedi:\n{e}")


def urun_sil_handler(self):
    urun_id, urun_adi = _get_selected_id_and_name(self)
    if urun_id is None:
        return
    _run_dialog(self, UrunSilDialog, urun_id, urun_adi,
                log_msg=f"Ürün silindi (dialog onaylandı) | ID: {urun_id} | Adı: {urun_adi}")


def stok_giris_cikis_handler(self):
    urun_id, urun_adi = _get_selected_id_and_name(self)
    if urun_id is None:
        return
    _run_dialog(self, StokHareketDialog, urun_id, urun_adi,
                log_msg=f"Stok girişi/çıkışı yapıldı (dialog onaylandı) | Ürün ID: {urun_id} | Adı: {urun_adi}")


def uretim_recetesi_tanimla_handler(parent):
    try:
        from ui.dialogs.receteler.dialog import RecetelerDialog
    except Exception as e:
        from PyQt5.QtWidgets import QMessageBox
        QMessageBox.critical(parent, "Reçeteler", f"Reçete diyalogu yüklenemedi:\n{e}")
        return
    dlg = RecetelerDialog(parent)
    dlg.exec_()


def uretim_baslat_handler(self):
    _run_dialog(self, UretimBaslatDialog,
                log_msg="Üretim işlemi başlatıldı (dialog onaylandı).")
