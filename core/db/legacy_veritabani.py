# veritabani.py
import sqlite3
from core.utils.logger import log_info, log_error

DB_PATH = "stok.db"

def veritabani_guncelle():
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS urunler (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                urun_adi TEXT,
                urun_tipi TEXT,
                barkod TEXT,
                miktar REAL,
                miktar_turu TEXT,
                min_seviye REAL,
                kime_ait TEXT,
                eklenme_tarihi TEXT
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS receteler (
                bitmis_urun TEXT,
                hammadde_adi TEXT,
                miktar REAL
            )
        """)

        log_info("Veritabanı güncellendi ve kontrol edildi.")
        conn.commit()
        conn.close()
    except Exception as e:
        log_error(f"Veritabanı güncellenirken hata oluştu: {e}")
