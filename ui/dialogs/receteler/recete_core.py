# =============================
# receteler/recete_core.py
# =============================
from PyQt5.QtWidgets import QDoubleSpinBox, QLineEdit, QTableWidget, QComboBox
from PyQt5.QtCore import QObject, QEvent, QLocale
from PyQt5.QtGui import QIntValidator
import sqlite3
from contextlib import closing
from core.utils.config import DB_PATH
from core.utils.logger import log_info, log_error

# ---- Hassasiyet / Limit ----
PREC_DECIMALS = 16
PREC_MAX = 1e12
PREC_STEP = 1e-9
SPIN_INT_MAX = 2_000_000_000

# ---- DB helpers ----

def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def _table_exists(cur, name: str) -> bool:
    cur.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?;", (name,))
    return cur.fetchone() is not None


def _column_exists(cur, table: str, col: str) -> bool:
    try:
        cur.execute(f"PRAGMA table_info({table})")
        return any(r[1] == col for r in cur.fetchall())
    except Exception:
        return False


def _name_col(cur):
    cur.execute("PRAGMA table_info(urunler)")
    cols = [r[1] for r in cur.fetchall()]
    for c in ("urun_adi", "ad", "isim", "urunIsmi", "urun"):
        if c in cols:
            return c
    return "urun_adi"


# ---- Şema / Migrasyon (idempotent) ----

def ensure_schema_and_migrate():
    with closing(get_conn()) as conn, closing(conn.cursor()) as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS recipes (
                id          INTEGER PRIMARY KEY,
                product_id  INTEGER NOT NULL UNIQUE,
                name        TEXT,
                notes       TEXT,
                FOREIGN KEY(product_id) REFERENCES urunler(id) ON DELETE CASCADE
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS recipe_items (
                id           INTEGER PRIMARY KEY,
                recipe_id    INTEGER NOT NULL,
                material_id  INTEGER NOT NULL,
                qty          REAL NOT NULL,
                FOREIGN KEY(recipe_id)   REFERENCES recipes(id)   ON DELETE CASCADE,
                FOREIGN KEY(material_id) REFERENCES urunler(id)  ON DELETE RESTRICT
            )
            """
        )
        cur.execute(
            """CREATE UNIQUE INDEX IF NOT EXISTS uq_recipe_item ON recipe_items(recipe_id, material_id)"""
        )
        cur.execute(
            """
            CREATE TRIGGER IF NOT EXISTS trg_recipe_items_qty_check
            BEFORE INSERT ON recipe_items
            FOR EACH ROW
            BEGIN
                SELECT CASE WHEN NEW.qty <= 0 THEN RAISE(ABORT, 'qty must be > 0') END;
            END;
            """
        )
        cur.execute(
            """
            CREATE TRIGGER IF NOT EXISTS trg_recipe_items_qty_check_upd
            BEFORE UPDATE ON recipe_items
            FOR EACH ROW
            BEGIN
                SELECT CASE WHEN NEW.qty <= 0 THEN RAISE(ABORT, 'qty must be > 0') END;
            END;
            """
        )
        conn.commit()


# ---- DAO'lar ----

def list_products_without_recipe_only_bitmis():
    with closing(get_conn()) as conn, closing(conn.cursor()) as cur:
        where_sql, where_params = _bitmis_where(cur)
        name_col = _name_col(cur)
        sql = f"""
            SELECT u.id, {name_col} AS urun_adi
            FROM urunler u
            WHERE {where_sql}
              AND NOT EXISTS (SELECT 1 FROM recipes r WHERE r.product_id = u.id)
            ORDER BY {name_col} COLLATE NOCASE
        """
        cur.execute(sql, where_params)
        return cur.fetchall()


def list_products_with_recipe_only_bitmis():
    with closing(get_conn()) as conn, closing(conn.cursor()) as cur:
        where_sql, where_params = _bitmis_where(cur)
        name_col = _name_col(cur)
        sql = f"""
            SELECT u.id, {name_col} AS urun_adi
            FROM urunler u
            WHERE {where_sql}
              AND EXISTS (SELECT 1 FROM recipes r WHERE r.product_id = u.id)
            ORDER BY {name_col} COLLATE NOCASE
        """
        cur.execute(sql, where_params)
        return cur.fetchall()


def list_materials_hammadde_only():
    with closing(get_conn()) as conn, closing(conn.cursor()) as cur:
        try:
            name_col = _name_col(cur)
            if _table_exists(cur, "urun_turleri") and _column_exists(cur, "urunler", "urun_turu_id"):
                cur.execute(
                    "SELECT id FROM urun_turleri WHERE LOWER(ad) IN ('hammadde','ham madde') LIMIT 1"
                )
                t = cur.fetchone()
                if t:
                    cur.execute(
                        f"""
                        SELECT id, {name_col} AS urun_adi, miktar_turu
                        FROM urunler
                        WHERE urun_turu_id=?
                        ORDER BY {name_col} COLLATE NOCASE
                        """,
                        (int(t[0]),),
                    )
                    return cur.fetchall()
        except Exception as e:
            log_error(f"Hammadde listesi alınamadı (özel filtre). Tüm listeye düşülüyor. | {e}")
        name_col = _name_col(cur)
        cur.execute(
            f"SELECT id, {name_col} AS urun_adi, miktar_turu FROM urunler ORDER BY {name_col} COLLATE NOCASE"
        )
        return cur.fetchall()


def get_recipe_id_by_product_id(product_id: int):
    with closing(get_conn()) as conn, closing(conn.cursor()) as cur:
        cur.execute("SELECT id FROM recipes WHERE product_id=?", (product_id,))
        r = cur.fetchone()
        return r[0] if r else None


def fetch_recipe_items(recipe_id: int):
    with closing(get_conn()) as conn, closing(conn.cursor()) as cur:
        name_col = _name_col(cur)
        sql = f"""
            SELECT m.id AS material_id, m.{name_col} AS urun_adi, ri.qty
            FROM recipe_items ri
            JOIN urunler m ON m.id = ri.material_id
            WHERE ri.recipe_id = ?
            ORDER BY m.{name_col} COLLATE NOCASE
        """
        cur.execute(sql, (recipe_id,))
        return cur.fetchall()


def _bitmis_where(cur):
    if _column_exists(cur, "urunler", "urun_tipi"):
        expr = "TRIM(COALESCE(u.urun_tipi,''))"
        return (
            f"""(
            {expr} LIKE 'bitmi%' OR
            {expr} LIKE 'Bitmi%' OR
            {expr} LIKE 'BITMI%' OR
            {expr} LIKE 'BİTMI%' OR
            {expr} LIKE 'BİTMİ%' OR
            {expr} LIKE 'BİTMİŞ%' OR
            {expr} LIKE 'Bitmiş%' OR
            {expr} LIKE 'bitmiş%' OR
            {expr} = 'Bitmiş' OR
            {expr} = 'bitmiş'
        )""",
            tuple(),
        )
    has_turleri = _table_exists(cur, "urun_turleri")
    has_turu_id = _column_exists(cur, "urunler", "urun_turu_id")
    if has_turleri and has_turu_id:
        cur.execute(
            """
            SELECT id FROM urun_turleri
            WHERE LOWER(ad) IN ('bitmis','bitmiş') OR LOWER(ad) LIKE 'bitmi%'
            LIMIT 1
            """
        )
        r = cur.fetchone()
        if r:
            return ("u.urun_turu_id = ?", (int(r[0]),))
        return ("1=0", tuple())
    return ("1=0", tuple())


# ---- Format helpers ----

def fmt_qty(q: float) -> str:
    try:
        if q is None:
            return "0"
        s = f"{float(q):.{PREC_DECIMALS}f}".rstrip("0").rstrip(".")
        return s if s else "0"
    except Exception:
        return str(q)


# ---- UI helpers ----

class DotToCommaFilter(QObject):
    def eventFilter(self, obj, event):
        if event.type() == QEvent.KeyPress and event.text() == ".":
            return True
        return False


class DigitsOnlyLineEdit(QLineEdit):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setValidator(QIntValidator(0, int(SPIN_INT_MAX), self))


_dot_to_comma_filter = DotToCommaFilter()


class TrimSpinBox(QDoubleSpinBox):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._loc = QLocale(QLocale.Turkish, QLocale.Turkey)
        self.setLocale(self._loc)
        if self.lineEdit():
            self.lineEdit().installEventFilter(_dot_to_comma_filter)

    def textFromValue(self, value):
        try:
            d = max(self.decimals(), 0)
            s = f"{float(value):.{d}f}".rstrip("0").rstrip(".")
            if s in ("", "-0"):
                s = "0"
            dp = self._loc.decimalPoint()
            return s.replace(".", dp)
        except Exception:
            return super().textFromValue(value)


def _safe_set_cell_widget(table: QTableWidget, row: int, col: int, widget):
    try:
        old = table.takeCellWidget(row, col)
        if old is not None:
            old.deleteLater()
    except Exception:
        pass
    table.setCellWidget(row, col, widget)


def is_adet_unit(unit: str) -> bool:
    u = (unit or "").strip().lower()
    return u in ("adet", "ad", "ad.", "sayim", "sayım")


def material_unit_from_cache(material_id, materials_cache) -> str:
    try:
        for rec in materials_cache:
            if int(rec["id"]) == int(material_id):
                return (rec["miktar_turu"] or "").strip().lower()
    except Exception:
        pass
    return ""