import sqlite3
from core.utils.config import DB_PATH
from core.services.hareket_service import stok_hareketi_ekle_tx
from core.utils.logger import log_info, log_exception
from .helpers import get_stock, get_name, HAREKET_TABLO
from .reverse import reverse_type, is_out_type

def geri_al_hareket(hareket_id: int) -> tuple[bool, str]:
    """
    Verilen hareket satırını YUMUŞAK geri al:
      - Orijinali 'reverted = 1' işaretle
      - Ters yönlü yeni bir hareket ekle (revert_of_id = orijinal id)
      - Stok güncellemesi tetikleyicilerle (trigger) olur
    Döner: (başarılı_mı: bool, mesaj: str)
    """
    try:
        with sqlite3.connect(DB_PATH, timeout=8, isolation_level=None) as conn:
            cur = conn.cursor()
            cur.execute("PRAGMA foreign_keys = ON;")
            cur.execute("PRAGMA journal_mode = WAL;")
            cur.execute("PRAGMA synchronous = NORMAL;")
            cur.execute("PRAGMA busy_timeout = 5000;")

            row = cur.execute(
                f"""
                SELECT urun_id,
                       COALESCE(hareket_turu, ''),
                       COALESCE(miktar, 0),
                       COALESCE(reverted, 0),
                       revert_of_id,
                       COALESCE(baglantili_islem_id, ''),
                       COALESCE(ref_no, '')
                FROM {HAREKET_TABLO}
                WHERE id = ?
                """,
                (hareket_id,)
            ).fetchone()

            if not row:
                return False, "Kayıt bulunamadı."

            urun_id, tip, miktar, reverted, revert_of_id, grup_id, ref_no = row
            tip = (tip or "").strip().lower()
            miktar = float(miktar or 0.0)

            if revert_of_id is not None:
                return False, "Bu kayıt bir 'geri alma' satırıdır; tekrar geri alınamaz."
            if reverted:
                return False, "Bu işlem zaten geri alınmış."
            if tip in {"undo", "geri al", "geri_al"}:
                return False, "Bu satır bir geri alma kaydı, tekrar geri alınamaz."

            ters_tip = reverse_type(tip)
            ters_is_out = is_out_type(ters_tip)

            current = get_stock(cur, int(urun_id))
            if ters_is_out is True and current + (-miktar) < -1e-9:
                urun_adi = get_name(cur, int(urun_id))
                return False, f"Stok yetersiz: {urun_adi} | mevcut {current}, gereken {miktar}"

            cur.execute("BEGIN IMMEDIATE")

            urun_adi = get_name(cur, int(urun_id))
            before = current
            after = (before - miktar) if ters_is_out is True else ((before + miktar) if ters_is_out is False else before)

            stok_hareketi_ekle_tx(
                cur=cur,
                urun_id=int(urun_id),
                urun_adi=urun_adi,
                islem_tipi=ters_tip,
                degisim_miktari=float(miktar),
                onceki_miktar=before,
                sonraki_miktar=after,
                aciklama=f"Geri alma (kaynak hareket_id={hareket_id})",
                baglantili_islem_id=grup_id or None,
            )

            new_id = cur.lastrowid
            cur.execute(f"UPDATE {HAREKET_TABLO} SET revert_of_id = ? WHERE id = ?", (int(hareket_id), int(new_id)))
            cur.execute(f"UPDATE {HAREKET_TABLO} SET reverted = 1 WHERE id = ?", (int(hareket_id),))

            conn.commit()

        log_info(f"Soft-UNDO tamam | hareket_id={hareket_id} -> yeni_id={new_id} | ters_tip={ters_tip}")
        return True, "İşlem geri alındı."

    except Exception as e:
        log_exception(f"Geri alma hatası (soft) | hareket_id={hareket_id} | Hata: {e}")
        return False, f"Geri alma başarısız: {e}"
