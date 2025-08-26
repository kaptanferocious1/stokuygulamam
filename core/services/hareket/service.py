from __future__ import annotations
import sqlite3
from typing import Optional

from core.utils.config import DB_PATH
from core.utils.logger import log_info, log_exception

from .normalize import normalize_hareket_turu
from .utils import generate_uuid
from .insert import insert_stok_hareket

def stok_hareketi_ekle(
    urun_id: int,
    urun_adi: str,
    islem_tipi: str,
    degisim_miktari: float,
    onceki_miktar: Optional[float],
    sonraki_miktar: Optional[float],
    aciklama: str = "",
    baglantili_islem_id: Optional[str] = None,
) -> Optional[str]:
    """
    Bağımsız kullanım: kendi bağlantısını açar/kapatır.
    Dönen: kullanılan ref_no (UUID) veya None.
    Not: Final şemada urun_adi/onceki/sonraki kolonları yoktur; açıklamaya yazılır.
    """
    # 1) UI metnini normalize et
    normalized, warn = normalize_hareket_turu(islem_tipi, degisim_miktari)
    if normalized is None:
        if warn:
            log_info(f"Hareket yazılmadı | Ürün ID: {urun_id} | Not: {warn}")
        return None

    # 2) Miktarı temizle (mutlak değer; 0 ise yazma)
    try:
        miktar = abs(float(degisim_miktari))
    except (TypeError, ValueError):
        log_exception(f"Hareket yazılmadı | Ürün ID: {urun_id} | Hata: miktar sayısal değil")
        return None
    if miktar == 0:
        log_info(f"Hareket yazılmadı | Ürün ID: {urun_id} | Not: miktar=0")
        return None

    ref_no = generate_uuid(baglantili_islem_id)

    # 3) Açıklama (insan okunur + pars edilebilir)
    extra_parts = []
    if urun_adi:
        extra_parts.append(f"urun_adi={urun_adi}")
    if onceki_miktar is not None:
        extra_parts.append(f"onceki={onceki_miktar}")
    if sonraki_miktar is not None:
        extra_parts.append(f"sonraki={sonraki_miktar}")
    if aciklama:
        extra_parts.append(f"not={aciklama}")
    aciklama_full = " | ".join(extra_parts) if extra_parts else None

    try:
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute("PRAGMA foreign_keys = ON;")
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute("PRAGMA synchronous = NORMAL;")

            conn.execute("BEGIN IMMEDIATE;")
            cur = conn.cursor()
            inserted = insert_stok_hareket(
                cur,
                urun_id=urun_id,
                hareket_turu=normalized,  # yönü trigger belirler
                miktar=miktar,            # her zaman pozitif
                ref_no=ref_no,
                aciklama=aciklama_full,
            )
            conn.commit()

        if inserted:
            log_info(
                f"Stok hareketi eklendi | Ürün ID: {urun_id} | Tip: {normalized} (src='{islem_tipi}') | "
                f"Miktar: {miktar} | ref_no={ref_no}"
            )
        else:
            log_info(f"Atlandı (idempotent) | Ürün ID: {urun_id} | ref_no={ref_no}")
        return ref_no

    except sqlite3.IntegrityError as e:
        log_exception(
            f"Hareket kaydı başarısız (IntegrityError) | Ürün ID: {urun_id} | Tip: {normalized} | Hata: {e}"
        )
        return None
    except Exception as e:
        log_exception(
            f"Hareket kaydı başarısız | Ürün ID: {urun_id} | Tip: {normalized} | Hata: {e}"
        )
        return None


def stok_hareketi_ekle_tx(
    cur: sqlite3.Cursor,
    urun_id: int,
    urun_adi: str,
    islem_tipi: str,
    degisim_miktari: float,
    onceki_miktar: Optional[float],
    sonraki_miktar: Optional[float],
    aciklama: str = "",
    baglantili_islem_id: Optional[str] = None,
) -> Optional[str]:
    """
    AYNI TRANSACTION içinde stok hareketi ekler.
    - cur: aktif transaction'a ait cursor olmalı
    - baglantili_islem_id: None ise otomatik UUID üretir (ref_no)
    """
    # 1) Normalize
    normalized, warn = normalize_hareket_turu(islem_tipi, degisim_miktari)
    if normalized is None:
        if warn:
            log_info(f"[TX] Hareket yazılmadı | Ürün ID: {urun_id} | Not: {warn}")
        return None

    # 2) Miktarı temizle (mutlak değer; 0 ise yazma)
    try:
        miktar = abs(float(degisim_miktari))
    except (TypeError, ValueError):
        log_exception(f"[TX] Hareket yazılmadı | Ürün ID: {urun_id} | Hata: miktar sayısal değil")
        return None
    if miktar == 0:
        log_info(f"[TX] Hareket yazılmadı | Ürün ID: {urun_id} | Not: miktar=0")
        return None

    ref_no = generate_uuid(baglantili_islem_id)

    # 3) Açıklama derle (format birebir korunuyor)
    extra_parts = []
    if urun_adi:
        extra_parts.append(f"urun_adi={urun_adi}")
    if onceki_miktar is not None:
        extra_parts.append(f"onceki={onceki_miktar}")
    if sonraki_miktar is not None:
        extra_parts.append(f"sonraki={sonraki_miktar}")
    if aciklama:
        extra_parts.append(f"not={aciklama}")
    aciklama_full = " | ".join(extra_parts) if extra_parts else None

    try:
        inserted = insert_stok_hareket(
            cur,
            urun_id=urun_id,
            hareket_turu=normalized,
            miktar=miktar,
            ref_no=ref_no,
            aciklama=aciklama_full,
        )
        if inserted:
            log_info(
                f"[TX] Stok hareketi eklendi | Ürün ID: {urun_id} | Tip: {normalized} (src='{islem_tipi}') | ref_no={ref_no}"
            )
        else:
            log_info(f"[TX] Atlandı (idempotent) | Ürün ID: {urun_id} | ref_no={ref_no}")
        return ref_no
    except sqlite3.IntegrityError as e:
        log_exception(f"[TX] stok_hareketi_ekle_tx (IntegrityError) | Ürün ID: {urun_id} | Hata: {e}")
        raise
    except Exception as e:
        log_exception(f"[TX] stok_hareketi_ekle_tx hata | Ürün ID: {urun_id} | Hata: {e}")
        raise
