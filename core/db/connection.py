# path: core/db/connection.py
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Union
from core.utils.logger import log_info, log_error

# --- DB yolu tespiti ---
try:
    from core.utils.config import DB_PATH as _DB_PATH
    DB_PATH = _DB_PATH
except (ImportError, AttributeError, Exception) as e:
    # Ortam değişkeni ile override edilebilir
    DB_PATH = os.getenv("STOK_DB_PATH", "stok.db")
    try:
        log_info(f"config.DB_PATH yüklenemedi ({e!r}); fallback olarak '{DB_PATH}' kullanılacak.")
    except Exception:
        pass


def _is_uri(path: str) -> bool:
    return isinstance(path, str) and path.lower().startswith("file:")


def _ensure_parent_dir(path: Union[str, os.PathLike]) -> None:
    """
    URI değilse ve parent klasör yoksa oluşturur.
    """
    if _is_uri(str(path)):
        return
    p = Path(path)
    parent = p.parent
    if str(parent) not in ("", ".") and not parent.exists():
        parent.mkdir(parents=True, exist_ok=True)


def _apply_pragmas(conn: sqlite3.Connection, busy_timeout_ms: int = 5000) -> None:
    """
    Bağlantı bazında PRAGMA ayarlarını uygular.
    """
    cur = conn.cursor()
    try:
        # Temel tutarlılık ve performans ayarları
        cur.execute("PRAGMA foreign_keys = ON;")
        cur.execute("PRAGMA journal_mode = WAL;")           # WAL moduna geçiş denemesi
        cur.execute("PRAGMA synchronous = NORMAL;")         # WAL ile önerilen seviye
        cur.execute(f"PRAGMA busy_timeout = {int(busy_timeout_ms)};")
        cur.execute("PRAGMA temp_store = MEMORY;")
        cur.execute("PRAGMA cache_size = -64000;")          # ~64 MB (negatif = KB)
        cur.execute("PRAGMA wal_autocheckpoint = 1000;")    # ~4MB (4KB sayfa varsayımı)

        # (Opsiyonel, SQLite sürümüne bağlı)
        try:
            cur.execute("PRAGMA trusted_schema = OFF;")
        except Exception:
            pass

        # Gerçekleşen journal_mode'u kontrol edelim
        mode = cur.execute("PRAGMA journal_mode;").fetchone()
        mode_val = (mode[0] if mode else "").lower()
        if mode_val != "wal":
            log_info(
                "PRAGMA journal_mode beklenen 'wal' yerine "
                f"'{mode_val}' olarak kaldı/ayarlanabildi. "
                "Ortam salt-okunur olabilir, dosya sistemi kısıtlı olabilir ya da bellek-içi DB kullanılıyor olabilir."
            )
    finally:
        cur.close()


def get_connection(
    timeout: float = 10.0,
    db_path: Union[str, os.PathLike, None] = None,
    check_same_thread: bool = True,
) -> sqlite3.Connection:
    """
    SQLite bağlantısı açar, satırları dict-benzeri döndürür ve PRAGMA'ları uygular.

    Args:
        timeout: Bağlantı lock bekleme süresi (sn).
        db_path: Opsiyonel farklı DB yolu (varsayılan global DB_PATH).
        check_same_thread: Çoklu thread kullanımında False yapılabilir (sorumluluk çağıranda).
    """
    path = str(db_path if db_path is not None else DB_PATH or "stok.db").strip()
    if not path:
        path = "stok.db"

    uri_flag = _is_uri(path)
    if not uri_flag:
        _ensure_parent_dir(path)

    try:
        conn = sqlite3.connect(
            path,
            timeout=timeout,
            detect_types=sqlite3.PARSE_DECLTYPES | sqlite3.PARSE_COLNAMES,
            uri=uri_flag,
            check_same_thread=check_same_thread,
        )
    except Exception as e:
        # Bağlantı aşamasında hata logla ve tekrar yükselt ki üst katman yakalayabilsin
        try:
            log_error(f"SQLite bağlantısı açılamadı ({path!r}): {e!r}")
        except Exception:
            pass
        raise

    conn.row_factory = sqlite3.Row

    # sqlite3.connect(timeout=...) saniye cinsinden; PRAGMA busy_timeout ise ms ister.
    busy_ms = int(round(timeout * 1000)) if timeout and timeout > 0 else 5000
    _apply_pragmas(conn, busy_timeout_ms=busy_ms)
    return conn


def veritabani_guncelle() -> None:
    """
    DDL içermez. Sadece bağlantı/PRAGMA düzeyinde sağlığı kontrol eder.
    (DDL işleri migrations.py üzerindedir.)
    - quick_check (hızlı bütünlük testi)
    - foreign_key_check (FK ihlalleri)
    - ANALYZE ve optimize (istatistik/plan iyileştirmesi)
    """
    try:
        with closing(get_connection()) as conn, closing(conn.cursor()) as cur:
            # Hızlı bütünlük testi
            try:
                qc = cur.execute("PRAGMA quick_check;").fetchone()
                if qc and str(qc[0]).lower() != "ok":
                    log_error(f"quick_check sonucu problem: {qc[0]}")
                else:
                    log_info("quick_check: ok")
            except Exception as e:
                log_error(f"quick_check çalıştırılamadı: {e!r}")

            # Foreign key ihlal raporu
            try:
                cur.execute("PRAGMA foreign_key_check;")
                fk_problems = cur.fetchall()
                if fk_problems:
                    # Çok büyük listelerde log şişmesini engelle
                    max_show = 20
                    shown = fk_problems[:max_show]
                    more = len(fk_problems) - len(shown)
                    log_error(f"Foreign key ihlali tespit edildi (ilk {len(shown)} kayıt): {shown}"
                              + (f" (+{more} kayıt daha)" if more > 0 else ""))
                else:
                    log_info("Foreign key kontrolü temiz.")
            except Exception as e:
                log_error(f"foreign_key_check çalıştırılamadı: {e!r}")

            # İstatistik/optimizasyon (yazma gerektirebilir)
            wrote = False
            try:
                cur.execute("ANALYZE;")
                wrote = True
            except Exception:
                # Salt-okunur veya sqlite_stat* tablosu izinleri nedeniyle başarısız olabilir
                pass

            try:
                cur.execute("PRAGMA optimize;")
                # optimize yazmıyor ama commit zararsız
            except Exception:
                pass

            if wrote:
                try:
                    conn.commit()
                except Exception:
                    pass

            log_info("Veritabanı bağlantı/PRAGMA doğrulaması tamamlandı.")

    except Exception as e:
        log_error(f"Veritabanı kontrol hatası: {e!r}")
