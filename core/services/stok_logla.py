# stok_logla.py
import sqlite3
from core.utils.config import DB_PATH  # DB_PATH her yerden ortak çekiliyor

def stok_hareket_ekle(urun_id, urun_adi, islem_turu, miktar, onceki_miktar, yeni_miktar, aciklama=""):
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()

        cursor.execute("""
            INSERT INTO stok_hareketleri (
                urun_id, urun_adi, islem_turu,
                miktar, onceki_miktar, yeni_miktar,
                aciklama
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            urun_id, urun_adi, islem_turu,
            miktar, onceki_miktar, yeni_miktar,
            aciklama
        ))

        conn.commit()
        conn.close()

    except Exception as e:
        print(f"Stok hareketi eklenemedi: {e}")
