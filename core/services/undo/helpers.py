import sqlite3
from core.utils.config import DB_PATH

URUN_TABLO = "urunler"
URUN_AD_KOLON = "urun_adi"
URUN_STOK_KOLON = "miktar"
HAREKET_TABLO = "stok_hareketleri"

def get_stock(cur, product_id: int) -> float:
    cur.execute(f"SELECT COALESCE({URUN_STOK_KOLON}, 0) FROM {URUN_TABLO} WHERE id = ?", (product_id,))
    r = cur.fetchone()
    if not r:
        raise ValueError(f"Ürün bulunamadı (id={product_id}).")
    return float(r[0] or 0.0)

def get_name(cur, product_id: int) -> str:
    cur.execute(f"SELECT {URUN_AD_KOLON} FROM {URUN_TABLO} WHERE id = ?", (product_id,))
    r = cur.fetchone()
    if not r:
        raise ValueError(f"Ürün bulunamadı (id={product_id}).")
    return str(r[0] or "")
