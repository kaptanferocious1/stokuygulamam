from __future__ import annotations
import sqlite3
from PyQt5.QtCore import QDateTime
from core.utils.config import DB_PATH
from core.utils.logger import log_exception

from .helpers import parse_dt_any

class MovementRepository:
    """
    DB erişimi ve satır yükleme/filtreleme işlerini içerir.
    """

    def reload_all_rows(self, urun_id: int):
        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.cursor()
            # Audit tablosu garanti
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS urun_guncelleme_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    urun_id INTEGER NOT NULL,
                    olusturma_zamani TEXT NOT NULL DEFAULT (datetime('now','localtime')),
                    aciklama TEXT
                )
            """)
            # Hareketler + update'ler birlikte
            cursor.execute("""
                SELECT
                    id,
                    COALESCE(olusturma_zamani, '') AS tarih,
                    COALESCE(hareket_turu, '')     AS islem_tipi,
                    COALESCE(miktar, 0)            AS degisim_miktari,
                    COALESCE(aciklama, '')         AS aciklama,
                    COALESCE(reverted, 0)          AS reverted,
                    revert_of_id,
                    baglantili_islem_id            AS grup_id,
                    COALESCE(ref_no, '')           AS ref_no
                FROM stok_hareketleri
                WHERE urun_id = ?
                UNION ALL
                SELECT
                    id,
                    COALESCE(olusturma_zamani, '') AS tarih,
                    'update'                        AS islem_tipi,
                    NULL                            AS degisim_miktari,
                    COALESCE(aciklama, '')          AS aciklama,
                    0                               AS reverted,
                    NULL                            AS revert_of_id,
                    NULL                            AS grup_id,
                    ''                              AS ref_no
                FROM urun_guncelleme_log
                WHERE urun_id = ?
                ORDER BY 2 DESC, 1 DESC
            """, (urun_id, urun_id))
            all_rows = cursor.fetchall()

            cursor.execute("SELECT COALESCE(miktar,0) FROM urunler WHERE id = ?", (urun_id,))
            row = cursor.fetchone()
            current_qty = float(row[0]) if row else 0.0

        return all_rows, current_qty

    def apply_filters(self, rows, start_dt: QDateTime, end_dt: QDateTime, type_code):
        """
        SQL'e dokunmadan, UI tarafında filtre uygular.
        """
        filtered = []
        use_date = not (start_dt > end_dt)
        for r in rows:
            _, tarih, tip, _, aciklama, *_ = r

            if tarih and use_date:
                dt = parse_dt_any(tarih)
                if dt.isValid():
                    if dt < start_dt or dt > end_dt:
                        continue

            tip_l = (tip or "").strip().lower()
            if type_code is not None:
                if type_code == "update":
                    # update algısı helpers.is_update_record'ta; burada tip 'update' ise devam
                    if tip_l != "update":
                        continue
                else:
                    if tip_l != type_code:
                        continue

            filtered.append(r)
        return filtered
