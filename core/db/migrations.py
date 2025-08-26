# core/db/migrations.py
import os
import sqlite3
from core.utils.config import DB_PATH
from core.utils.logger import log_info, log_error

SCHEMA_FILE = os.path.join(os.path.dirname(__file__), "schema.sql")

def _connect():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    cur.execute("PRAGMA foreign_keys = ON;")
    cur.execute("PRAGMA journal_mode = WAL;")
    cur.execute("PRAGMA synchronous = NORMAL;")
    return conn

def _column_exists(cur, table: str, column: str) -> bool:
    cur.execute(f"PRAGMA table_info({table})")
    rows = cur.fetchall()
    for r in rows:
        name = r["name"] if isinstance(r, sqlite3.Row) else r[1]
        if name == column:
            return True
    return False

def _index_exists(cur, index_name: str) -> bool:
    cur.execute("SELECT name FROM sqlite_master WHERE type='index' AND name = ?;", (index_name,))
    return cur.fetchone() is not None

def _table_exists(cur, table: str) -> bool:
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name = ?;", (table,))
    return cur.fetchone() is not None

def _apply_schema_file(cur):
    if not os.path.isfile(SCHEMA_FILE):
        log_info("schema.sql bulunamadı; dosyasız devam ediliyor.")
        return
    with open(SCHEMA_FILE, "r", encoding="utf-8") as f:
        sql = f.read()
    cur.executescript(sql)
    log_info("schema.sql uygulandı.")

def _ensure_base_tables(cur):
    """
    Eski veritabanları için en temel tabloları güvence altına alır.
    Not: Önce schema.sql uygulanır; burada CREATE IF NOT EXISTS idempotent.
    """
    cur.execute("""
        CREATE TABLE IF NOT EXISTS urunler (
            id INTEGER PRIMARY KEY,
            urun_adi TEXT NOT NULL
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS stok_hareketleri (
            id INTEGER PRIMARY KEY,
            urun_id INTEGER NOT NULL,
            hareket_turu TEXT NOT NULL,
            miktar REAL NOT NULL
        )
    """)
    # Gerektiğinde geniş tanımlar schema.sql'den gelmiştir.

def _ensure_columns_and_indexes(cur):
    # ---- urunler: eski DB’lerden gelebilecek eksik sütunlar ----
    for col, ddl in [
        ("urun_tipi",        "ALTER TABLE urunler ADD COLUMN urun_tipi TEXT"),
        ("urun_turu_id",     "ALTER TABLE urunler ADD COLUMN urun_turu_id INTEGER"),
        ("barkod",           "ALTER TABLE urunler ADD COLUMN barkod TEXT UNIQUE"),
        ("miktar",           "ALTER TABLE urunler ADD COLUMN miktar REAL NOT NULL DEFAULT 0"),
        ("miktar_turu",      "ALTER TABLE urunler ADD COLUMN miktar_turu TEXT NOT NULL DEFAULT 'adet'"),
        ("minimum_seviye",   "ALTER TABLE urunler ADD COLUMN minimum_seviye REAL NOT NULL DEFAULT 0"),
        ("kime_ait",         "ALTER TABLE urunler ADD COLUMN kime_ait TEXT"),
        ("eklenme_tarihi",   "ALTER TABLE urunler ADD COLUMN eklenme_tarihi TEXT NOT NULL DEFAULT (datetime('now','localtime'))"),
        ("guncellenme_tarihi","ALTER TABLE urunler ADD COLUMN guncellenme_tarihi TEXT NOT NULL DEFAULT (datetime('now','localtime'))"),
    ]:
        if not _column_exists(cur, "urunler", col):
            cur.execute(ddl)

    # indeksler
    if not _index_exists(cur, "idx_urunler_adi"):
        cur.execute("CREATE INDEX IF NOT EXISTS idx_urunler_adi ON urunler(urun_adi COLLATE NOCASE)")
    if not _index_exists(cur, "idx_urunler_tur"):
        cur.execute("CREATE INDEX IF NOT EXISTS idx_urunler_tur ON urunler(urun_turu_id)")
    # NOT: 'ux_urunler_id' ve 'ux_urunler_ad' (UNIQUE) YOK – gereksiz/çatışmalı

    # ---- stok_hareketleri: eksik kolonlar ----
    for col, ddl in [
        ("ref_no",               "ALTER TABLE stok_hareketleri ADD COLUMN ref_no TEXT"),
        ("baglantili_islem_id",  "ALTER TABLE stok_hareketleri ADD COLUMN baglantili_islem_id TEXT"),
        ("reverted",             "ALTER TABLE stok_hareketleri ADD COLUMN reverted INTEGER NOT NULL DEFAULT 0"),
        ("revert_of_id",         "ALTER TABLE stok_hareketleri ADD COLUMN revert_of_id INTEGER"),
        ("aciklama",             "ALTER TABLE stok_hareketleri ADD COLUMN aciklama TEXT"),
        ("olusturma_zamani",     "ALTER TABLE stok_hareketleri ADD COLUMN olusturma_zamani TEXT NOT NULL DEFAULT (datetime('now','localtime'))"),
    ]:
        if not _column_exists(cur, "stok_hareketleri", col):
            cur.execute(ddl)

    # indeksler
    if not _index_exists(cur, "idx_stok_har_urun"):
        cur.execute("CREATE INDEX IF NOT EXISTS idx_stok_har_urun ON stok_hareketleri(urun_id)")
    if not _index_exists(cur, "idx_stok_har_time"):
        cur.execute("CREATE INDEX IF NOT EXISTS idx_stok_har_time ON stok_hareketleri(olusturma_zamani)")
    if not _index_exists(cur, "idx_stok_har_urun_time"):
        cur.execute("CREATE INDEX IF NOT EXISTS idx_stok_har_urun_time ON stok_hareketleri(urun_id, olusturma_zamani)")
    if not _index_exists(cur, "ix_hareketleri_refno"):
        cur.execute("CREATE INDEX IF NOT EXISTS ix_hareketleri_refno ON stok_hareketleri(ref_no)")
    if not _index_exists(cur, "ix_hareketleri_group"):
        cur.execute("CREATE INDEX IF NOT EXISTS ix_hareketleri_group ON stok_hareketleri(baglantili_islem_id)")
    if not _index_exists(cur, "ix_hareketleri_revert_of"):
        cur.execute("CREATE INDEX IF NOT EXISTS ix_hareketleri_revert_of ON stok_hareketleri(revert_of_id)")

def veritabani_guncelle():
    """
    Uygulama başında çağrılır. Şema dosyasını uygular, eksik tablolar/sütunlar/indeksleri tamamlar.
    Idempotent’tir; tekrar çağrılabilir.
    """
    log_info(f"DB migrate başlatıldı | PATH={DB_PATH}")
    conn = None
    try:
        conn = _connect()
        cur = conn.cursor()

        # 1) Şema dosyasını uygula (varsa)
        _apply_schema_file(cur)

        # 2) Temel tabloların varlığını garanti et
        _ensure_base_tables(cur)

        # 3) Eksik kolon ve indeksleri tamamla
        _ensure_columns_and_indexes(cur)

        conn.commit()

        # 4) FK kontrolü (log)
        cur.execute("PRAGMA foreign_key_check;")
        fk = cur.fetchall()
        if fk:
            log_error(f"Foreign key ihlalleri: {fk}")
        else:
            log_info("Foreign key kontrolü temiz.")

        # 5) ANALYZE
        try:
            cur.execute("ANALYZE;")
        except Exception:
            pass

        log_info("DB migrate tamamlandı.")
    except Exception as e:
        if conn:
            try: conn.rollback()
            except Exception: pass
        log_error(f"DB migrate hata: {e}")
        raise
    finally:
        if conn:
            try: conn.close()
            except Exception: pass

def migrate():
    return veritabani_guncelle()
