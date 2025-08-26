from __future__ import annotations
import sqlite3
from typing import Optional
from .consts import ALLOWED_TUR

def insert_stok_hareket(
    cur: sqlite3.Cursor,
    *,
    urun_id: int,
    hareket_turu: str,
    miktar: float,
    ref_no: Optional[str] = None,
    aciklama: Optional[str] = None,
) -> bool:
    """
    Final şemaya uygun tek INSERT noktası.
    Idempotency: Eğer aynı ref_no ile bir kayıt varsa INSERT atlanır ve False döner.
    """
    if hareket_turu not in ALLOWED_TUR:
        raise ValueError(f"Geçersiz hareket_turu: {hareket_turu} (izinli: {sorted(ALLOWED_TUR)})")
    try:
        miktar = float(miktar)
    except (TypeError, ValueError):
        raise ValueError("miktar sayısal olmalı")
    if miktar <= 0:
        raise ValueError("miktar > 0 olmalı")

    # Idempotency kontrolü
    if ref_no:
        row = cur.execute("SELECT 1 FROM stok_hareketleri WHERE ref_no = ? LIMIT 1", (ref_no,)).fetchone()
        if row:
            return False  # zaten yazılmış

    cur.execute(
        """
        INSERT INTO stok_hareketleri (
            urun_id, hareket_turu, miktar, ref_no, aciklama
        ) VALUES (?, ?, ?, ?, ?)
        """,
        (int(urun_id), hareket_turu, miktar, ref_no, aciklama),
    )
    return True
