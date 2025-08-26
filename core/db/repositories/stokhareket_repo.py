# stokhareket.py
# Stok hareketi kayıt yardımcıları
# - stok_hareketi_ekle_tx(cur=...)  : AYNI transaction içinde ekleme
# - stok_hareketi_ekle(...)         : Bağımsız ekleme (tek başına çağır)
# - hareketleri_listele(...), son_hareketi_getir(...): basit rapor yardımcıları

import sqlite3
from datetime import datetime
from typing import Optional, List, Tuple, Any, Dict

from core.utils.config import DB_PATH
from logger import log_error

TABLE_NAME = "stok_hareketleri"

# Not: Sende tablo kolon adları farklıysa burayı kendi şemanla eşleştir.
INSERT_SQL = f"""
INSERT INTO {TABLE_NAME} (
    urun_id, urun_adi, islem_tipi, degisim_miktari,
    onceki_miktar, sonraki_miktar, aciklama, created_at
) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
"""

SELECT_BASE = f"""
SELECT id, urun_id, urun_adi, islem_tipi, degisim_miktari,
       onceki_miktar, sonraki_miktar, aciklama, created_at
FROM {TABLE_NAME}
"""

def _now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def stok_hareketi_ekle_tx(
    cur: sqlite3.Cursor,
    urun_id: int,
    urun_adi: str,
    islem_tipi: str,
    degisim_miktari: float,
    onceki_miktar: float,
    sonraki_miktar: float,
    aciklama: Optional[str] = None,
) -> None:
    """
    AYNI TRANSACTION içinde stok hareketi ekler.
    'cur' mevcut transaction'ın cursor'ı olmalı (BEGIN ... aktifken).
    Hata yükseltir; üst katman rollback edebilir.
    """
    try:
        cur.execute(
            INSERT_SQL,
            (
                int(urun_id),
                str(urun_adi),
                str(islem_tipi),
                float(degisim_miktari),
                float(onceki_miktar),
                float(sonraki_miktar),
                aciklama,
                _now_str(),
            ),
        )
    except Exception as e:
        log_error(f"stok_hareketi_ekle_tx hata: {e}")
        raise


def stok_hareketi_ekle(
    urun_id: int,
    urun_adi: str,
    islem_tipi: str,
    degisim_miktari: float,
    onceki_miktar: float,
    sonraki_miktar: float,
    aciklama: Optional[str] = None,
) -> None:
    """
    Bağımsız kullanım içindir (kendi bağlantısını açar/kapatır).
    Transaction yönetimi kendi içinde yapılır.
    """
    conn = None
    cur = None
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("PRAGMA foreign_keys = ON;")
        cur.execute("PRAGMA journal_mode = WAL;")
        cur.execute("PRAGMA synchronous = NORMAL;")

        conn.execute("BEGIN IMMEDIATE")
        stok_hareketi_ekle_tx(
            cur=cur,
            urun_id=urun_id,
            urun_adi=urun_adi,
            islem_tipi=islem_tipi,
            degisim_miktari=degisim_miktari,
            onceki_miktar=onceki_miktar,
            sonraki_miktar=sonraki_miktar,
            aciklama=aciklama,
        )
        conn.commit()
    except Exception as e:
        try:
            if conn:
                conn.rollback()
        except Exception:
            pass
        log_error(f"stok_hareketi_ekle hata: {e}")
        raise
    finally:
        try:
            if cur:
                cur.close()
        except Exception:
            pass
        try:
            if conn:
                conn.close()
        except Exception:
            pass


def hareketleri_listele(
    urun_id: Optional[int] = None,
    limit: int = 100,
    offset: int = 0,
    ters_sirala: bool = True,
) -> List[Dict[str, Any]]:
    """
    Basit listeleme yardımcı fonksiyonu.
    """
    order = "DESC" if ters_sirala else "ASC"
    params: Tuple[Any, ...]
    if urun_id is None:
        sql = f"{SELECT_BASE} ORDER BY created_at {order}, id {order} LIMIT ? OFFSET ?"
        params = (int(limit), int(offset))
    else:
        sql = f"{SELECT_BASE} WHERE urun_id = ? ORDER BY created_at {order}, id {order} LIMIT ? OFFSET ?"
        params = (int(urun_id), int(limit), int(offset))

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        cur = conn.cursor()
        cur.execute(sql, params)
        rows = cur.fetchall()
        return [dict(row) for row in rows]
    finally:
        try:
            cur.close()
        except Exception:
            pass
        conn.close()


def son_hareketi_getir(urun_id: int) -> Optional[Dict[str, Any]]:
    """
    Verilen ürün için en son hareketi döndürür (yoksa None).
    """
    sql = f"""
    {SELECT_BASE}
    WHERE urun_id = ?
    ORDER BY created_at DESC, id DESC
    LIMIT 1
    """
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        cur = conn.cursor()
        cur.execute(sql, (int(urun_id),))
        row = cur.fetchone()
        return dict(row) if row else None
    finally:
        try:
            cur.close()
        except Exception:
            pass
        conn.close()
