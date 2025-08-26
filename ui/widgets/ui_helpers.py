# ui_helpers.py
# - Paged (LIMIT/OFFSET) listeleme
# - Global & kolon bazlı filtreler
# - Hızlı CSV dışa aktar (mevcut filtrelerle T Ü M eşleşenler)

import sqlite3
import csv
from contextlib import closing
from PyQt5.QtWidgets import (
    QApplication, QTableWidgetItem, QMessageBox,
    QHeaderView, QAbstractItemView, QTableWidget, QTableView, QLabel
)
from PyQt5.QtCore import Qt, QTimer, QObject, QEvent, QPoint
from PyQt5.QtGui import QGuiApplication, QCursor
from core.utils.logger import log_info, log_error

# DB_PATH'i merkezi config'den almaya çalış; yoksa stok.db'ye düş
try:
    from core.utils.config import DB_PATH
except Exception:
    DB_PATH = "stok.db"
    
# Varsayılan üst sınır (sayfa başına)
DEFAULT_PAGE_SIZE = 100

# Toast süresi (ms)
COPY_TOAST_MS = 1800


# ---------------------------- #
#   Küçük yardımcılar          #
# ---------------------------- #

def _show_toast(owner, text: str, ms: int = COPY_TOAST_MS):
    """İmleç yakınında kısa süre görünen mini bildirim."""
    try:
        if owner is None:
            return
        top = owner.window() or owner

        toast = QLabel(top)
        toast.setText(text)
        toast.setAlignment(Qt.AlignCenter)
        toast.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        toast.setStyleSheet("""
            QLabel {
                background: rgba(255, 252, 230, 0.98);
                color: #111;
                border: 1px solid rgba(0,0,0,0.25);
                border-radius: 8px;
                padding: 6px 10px;
                font-weight: 600;
            }
        """)
        toast.adjustSize()

        gp = QCursor.pos()
        lp = top.mapFromGlobal(gp) + QPoint(14, 14)
        x = max(6, min(lp.x(), top.width() - toast.width() - 6))
        y = max(6, min(lp.y(), top.height() - toast.height() - 6))
        toast.move(x, y)
        toast.show()
        toast.raise_()

        QTimer.singleShot(ms, toast.deleteLater)
    except Exception:
        pass


def _copy_to_clipboard(text: str, owner=None, ms: int = COPY_TOAST_MS):
    try:
        QGuiApplication.clipboard().setText("" if text is None else str(text))
        _show_toast(owner, "Kopyalandı", ms)
    except Exception:
        pass


def _clean(s) -> str:
    """Satır kopyasında düzeni bozmasın diye metni sadeleştir."""
    try:
        return ("" if s is None else str(s)).replace("\r", " ").replace("\n", " ").strip()
    except Exception:
        return ""


def _visible_cols(view):
    """Görünür kolonların indekslerini sırayla döndür."""
    try:
        if isinstance(view, QTableWidget):
            return [c for c in range(view.columnCount()) if not view.isColumnHidden(c)]
        # QTableView
        model = view.model()
        if model is None:
            return []
        cols = []
        for c in range(model.columnCount()):
            hidden = getattr(view, "isColumnHidden", lambda _c: False)(c)
            if not hidden:
                cols.append(c)
        return cols
    except Exception:
        return []


def _headers_list(view, only_visible=True):
    """Kolon başlık metinleri listesi."""
    cols = _visible_cols(view) if only_visible else range(
        view.columnCount() if isinstance(view, QTableWidget) else (view.model().columnCount() if view.model() else 0)
    )
    names = []
    try:
        if isinstance(view, QTableWidget):
            for c in cols:
                item = view.horizontalHeaderItem(c)
                names.append(_clean(item.text() if item else ""))
        else:
            model = view.model()
            for c in cols:
                names.append(_clean(model.headerData(c, Qt.Horizontal, Qt.DisplayRole)))
    except Exception:
        pass
    return [n if n else f"Kolon {i+1}" for i, n in enumerate(names)]


def _row_values_list(view, row: int, only_visible=True):
    """Satırdaki hücre metinlerini listeler."""
    cols = _visible_cols(view) if only_visible else range(
        view.columnCount() if isinstance(view, QTableWidget) else (view.model().columnCount() if view.model() else 0)
    )
    vals = []
    try:
        if isinstance(view, QTableWidget):
            for c in cols:
                it = view.item(row, c)
                vals.append(_clean(it.text() if it else ""))
        else:
            model = view.model()
            if model is None:
                return []
            for c in cols:
                idx = model.index(row, c)
                vals.append(_clean(model.data(idx, Qt.DisplayRole)))
    except Exception:
        pass
    return vals


def _row_text_pretty(view, row: int) -> str:
    """
    Satırı okunaklı biçimde kopyala:
        ID: 9427
        Ürün Adı: OCEAN JJ
        ...
    (Sadece GÖRÜNÜR kolonlar, sırasıyla.)
    """
    headers = _headers_list(view, only_visible=True)
    values  = _row_values_list(view, row, only_visible=True)
    lines = [f"{h}: {values[i] if i < len(values) else ''}" for i, h in enumerate(headers)]
    return "\n".join(lines)


# ---------------------------- #
#  TÜM TABLOLAR İÇİN TEK NOKTA #
# ---------------------------- #

class _VHCopyFilter(QObject):
    """Dikey başlık viewport'unda SADECE çift tık → satırı (dikey formatta) kopyala."""
    def __init__(self, view, vh):
        super().__init__(view)
        self._view = view
        self._vh = vh

    def eventFilter(self, obj, ev):
        try:
            if ev.type() == QEvent.MouseButtonDblClick:
                row = self._vh.logicalIndexAt(ev.pos())
                if row >= 0:
                    _copy_to_clipboard(_row_text_pretty(self._view, row), self._view)
                    return True
        except Exception:
            pass
        return False


class _VHDoubleClickHelper(QObject):
    """
    Sinyallerle çift tık tespiti: sectionPressed iki kez kısa aralıkta → kopyala.
    (Tema/sistem farklılıklarında yedek çözüm.)
    """
    def __init__(self, view, vh):
        super().__init__(view)
        self._view = view
        self._vh = vh
        self._pending_row = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        app = QApplication.instance()
        interval = 400 if app is None else app.doubleClickInterval()
        self._timer.setInterval(int(interval))

        if hasattr(vh, "sectionPressed"):
            vh.sectionPressed.connect(self._on_pressed)
        elif hasattr(vh, "sectionClicked"):
            vh.sectionClicked.connect(self._on_pressed)

    def _on_pressed(self, row: int):
        try:
            if self._pending_row == row and self._timer.isActive():
                self._timer.stop()
                _copy_to_clipboard(_row_text_pretty(self._view, row), self._view)
                self._pending_row = None
            else:
                self._pending_row = row
                self._timer.start()
        except Exception:
            pass


def _attach_copy_handlers(view):
    """
    Hücreye çift tık -> hücre metni kopyala
    Satır numarasına SADECE çift tık -> satır kopyala (dikey format)
    (Yalnızca 1 kez bağlanır)
    """
    if getattr(view, "_copy_hooks_set", False):
        return

    try:
        # QTableWidget: itemDoubleClicked
        if isinstance(view, QTableWidget):
            view.itemDoubleClicked.connect(
                lambda it: _copy_to_clipboard(it.text() if it else "", view)
            )

        # QTableView geneli: doubleClicked(QModelIndex)
        if hasattr(view, "doubleClicked"):
            view.doubleClicked.connect(
                lambda idx: _copy_to_clipboard(
                    (view.item(idx.row(), idx.column()).text()
                     if isinstance(view, QTableWidget) and view.item(idx.row(), idx.column())
                     else ("" if view.model() is None else ("" if view.model().data(idx, Qt.DisplayRole) is None else str(view.model().data(idx, Qt.DisplayRole))))),
                    view
                )
            )
    except Exception:
        pass

    # Dikey başlık (satır numarası) -> SADECE çift tık ile satır kopyala
    try:
        vh = view.verticalHeader()
        if vh:
            if hasattr(vh, "setSectionsClickable"):
                vh.setSectionsClickable(True)
            if hasattr(vh, "setHighlightSections"):
                vh.setHighlightSections(True)

            # 1) Sinyal tabanlı çift tık dedektörü
            if not hasattr(vh, "_vh_dc_helper"):
                vh._vh_dc_helper = _VHDoubleClickHelper(view, vh)

            # 2) Olay filtresi yedeği (viewport üzerinden gerçek double-click)
            vp = vh.viewport() if hasattr(vh, "viewport") else None
            if vp and not hasattr(vh, "_vh_copy_filter"):
                filt = _VHCopyFilter(view, vh)
                vp.installEventFilter(filt)
                vh._vh_copy_filter = filt
    except Exception:
        pass

    view._copy_hooks_set = True


def apply_table_full_text(view):
    """
    Verilen QTableWidget/QTableView'e:
      - Elips kapalı (… yok)
      - Word wrap açık
      - Satır yüksekliği içeriğe göre otomatik
      - Kolon daralınca yeniden ölç
      - Çift tıkla kopyala davranışları
    """
    try:
        if hasattr(view, "setTextElideMode"):
            view.setTextElideMode(Qt.ElideNone)
        if hasattr(view, "setWordWrap"):
            view.setWordWrap(True)

        if hasattr(view, "setHorizontalScrollMode"):
            view.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        if hasattr(view, "setVerticalScrollMode"):
            view.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)

        vh = view.verticalHeader()
        if vh:
            vh.setSectionResizeMode(QHeaderView.ResizeToContents)
            vh.setMinimumSectionSize(24)

        def _recalc():
            try:
                view.resizeRowsToContents()
            except Exception:
                pass

        if not getattr(view, "_full_text_hooks_set", False):
            hh = view.horizontalHeader()
            if hh:
                hh.sectionResized.connect(lambda *_: QTimer.singleShot(0, _recalc))
            if view.model() is not None:
                view.model().dataChanged.connect(lambda *_: QTimer.singleShot(0, _recalc))
            view._full_text_hooks_set = True

        _attach_copy_handlers(view)
        QTimer.singleShot(0, _recalc)

    except Exception:
        pass


class _TableDefaultsFilter(QObject):
    """
    App genelinde gösterilen tüm tabloları tek noktadan ayarla.
    Ayrıca UYGULAMA-ÇAPINDA dikey başlıkta çift tık yakalama (en sağlam yöntem).
    """
    def eventFilter(self, obj, ev):
        try:
            # Tablolar ilk gösterildiğinde varsayılanları uygula
            if ev.type() == QEvent.Show:
                if isinstance(obj, (QTableWidget, QTableView)) and not obj.property("_full_text_applied"):
                    apply_table_full_text(obj)
                    obj.setProperty("_full_text_applied", True)
                return False

            # --- Global: dikey başlıkta çift tık ile satır kopyalama ---
            if ev.type() == QEvent.MouseButtonDblClick:
                # Hedef bir QHeaderView mı, yoksa onun viewport'u mu?
                header = None
                if isinstance(obj, QHeaderView):
                    header = obj
                else:
                    p = getattr(obj, "parent", lambda: None)()
                    if isinstance(p, QHeaderView):
                        header = p

                if header and header.orientation() == Qt.Vertical:
                    # Header hangi tabloya bağlı?
                    view = header.parent()
                    while view and not isinstance(view, (QTableWidget, QTableView)):
                        view = getattr(view, "parent", lambda: None)()

                    if view:
                        vp = header.viewport() if hasattr(header, "viewport") else header
                        pos_in_vp = ev.pos() if obj is vp else vp.mapFrom(obj, ev.pos())
                        row = header.logicalIndexAt(pos_in_vp)
                        if row >= 0:
                            _copy_to_clipboard(_row_text_pretty(view, row), view)
                            return True  # olayı tükettik
        except Exception:
            pass

        return False


def install_global_table_defaults(app):
    """
    main'de BİR KEZ çağırın:
        from ui.widgets.ui_helpers import install_global_table_defaults
        app = QApplication(sys.argv)
        install_global_table_defaults(app)
    """
    try:
        filt = _TableDefaultsFilter(app)
        app.installEventFilter(filt)
        app._table_defaults_filter = filt  # GC koruması
    except Exception:
        pass


# ---------------------------- #
#   TABLO DOLDURMA/YARDIMCILAR #
# ---------------------------- #

def _qitem(text, align=Qt.AlignCenter, editable=False):
    it = QTableWidgetItem("" if text is None else str(text))
    it.setTextAlignment(align)
    if not editable:
        it.setFlags(it.flags() & ~Qt.ItemIsEditable)
    return it


def _populate_table_safe(table_widget, rows):
    """Güvenli doldurma + görünürlük garantisi."""
    apply_table_full_text(table_widget)

    sorting_prev = table_widget.isSortingEnabled()
    table_widget.setSortingEnabled(False)
    table_widget.setUpdatesEnabled(False)
    try:
        table_widget.clearContents()
        table_widget.setRowCount(0)

        for row in rows:
            r = table_widget.rowCount()
            table_widget.insertRow(r)
            table_widget.setItem(r, 0, _qitem(row[0]))
            table_widget.setItem(r, 1, _qitem(row[1]))
            table_widget.setItem(r, 2, _qitem(row[2]))
            table_widget.setItem(r, 3, _qitem(row[3]))
            table_widget.setItem(r, 4, _qitem(row[4]))
            table_widget.setItem(r, 5, _qitem(row[5]))
            table_widget.setItem(r, 6, _qitem(row[6]))
            table_widget.setItem(r, 7, _qitem(row[7]))
            table_widget.setItem(r, 8, _qitem(row[8]))

        header = table_widget.horizontalHeader()
        try:
            header.setDefaultAlignment(Qt.AlignCenter)
        except Exception:
            pass
        for c in range(table_widget.columnCount()):
            hi = table_widget.horizontalHeaderItem(c)
            if hi:
                hi.setTextAlignment(Qt.AlignCenter)

    finally:
        table_widget.setUpdatesEnabled(True)
        table_widget.setSortingEnabled(sorting_prev)
        try:
            table_widget.resizeRowsToContents()
        except Exception:
            pass


def _escape_like(s: str) -> str:
    return s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _parse_numeric_filter(text: str):
    if not text:
        return None, None
    t = text.replace(" ", "")
    op = None
    for candidate in ["<=", ">=", "!=", "<>", "<", ">", "="]:
        if t.startswith(candidate):
            op = candidate
            num = t[len(candidate):]
            break
    if op is None:
        num = t
        op = "="
    try:
        val = float(num)
        return f"{op} ?", val
    except Exception:
        return None, None


def _build_where_and_params(global_search: str, col_filters: dict):
    where = []
    params = []

    gs = (global_search or "").strip()
    if gs:
        like = f"%{_escape_like(gs)}%"
        where.append("(u.urun_adi LIKE ? ESCAPE '\\' COLLATE NOCASE OR u.barkod LIKE ? ESCAPE '\\' COLLATE NOCASE)")
        params.extend([like, like])

    if col_filters:
        s = (col_filters.get("id") or "").strip()
        if s:
            frag, val = _parse_numeric_filter(s)
            if frag:
                where.append(f"u.id {frag}")
                params.append(val)

        for key, col in [
            ("urun_adi", "u.urun_adi"),
            ("urun_tipi", "u.urun_tipi"),
            ("barkod", "u.barkod"),
            ("kime_ait", "u.kime_ait"),
            ("miktar_turu", "u.miktar_turu"),
        ]:
            s = (col_filters.get(key) or "").strip()
            if s:
                like = f"%{_escape_like(s)}%"
                where.append(f"{col} LIKE ? ESCAPE '\\' COLLATE NOCASE")
                params.append(like)

        s = (col_filters.get("miktar") or "").strip()
        if s:
            frag, val = _parse_numeric_filter(s)
            if frag:
                where.append(f"u.miktar {frag}")
                params.append(val)

        s = (col_filters.get("minimum_seviye") or "").strip()
        if s:
            frag, val = _parse_numeric_filter(s)
            if frag:
                where.append(f"u.minimum_seviye {frag}")
                params.append(val)

        s = (col_filters.get("eklenme_tarihi") or "").strip()
        if s:
            like = f"%{_escape_like(s)}%"
            where.append("u.eklenme_tarihi LIKE ? ESCAPE '\\'")
            params.append(like)

    where_sql = ("WHERE " + " AND ".join(where)) if where else ""
    return where_sql, params


def verileri_yukle_paged(table_widget, global_search: str, col_filters: dict,
                         page: int = 1, page_size: int = DEFAULT_PAGE_SIZE) -> int:
    try:
        page = max(1, int(page or 1))
        page_size = max(1, int(page_size or DEFAULT_PAGE_SIZE))
        offset = (page - 1) * page_size

        where_sql, params = _build_where_and_params(global_search, col_filters)

        sql_count = f"SELECT COUNT(1) FROM urunler u {where_sql}"
        sql_page = f"""
            SELECT
                u.id,
                u.urun_adi,
                COALESCE(u.urun_tipi, '')      AS urun_tipi,
                COALESCE(u.barkod, '')         AS barkod,
                COALESCE(u.miktar, 0)          AS miktar,
                COALESCE(u.miktar_turu, '')    AS miktar_turu,
                COALESCE(u.minimum_seviye, 0)  AS min_seviye,
                COALESCE(u.kime_ait, '')       AS kime_ait,
                COALESCE(u.eklenme_tarihi, '') AS eklenme_tarihi
            FROM urunler u
            {where_sql}
            ORDER BY u.id DESC
            LIMIT ? OFFSET ?
        """

        with closing(sqlite3.connect(DB_PATH, timeout=10)) as conn, closing(conn.cursor()) as cur:
            cur.execute("PRAGMA busy_timeout = 8000;")
            total = cur.execute(sql_count, params).fetchone()[0]
            rows = cur.execute(sql_page, params + [page_size, offset]).fetchall()

        _populate_table_safe(table_widget, rows)
        log_info(f"Sayfa {page} yüklendi | {len(rows)}/{total}")
        return total

    except Exception as e:
        log_error("Veriler (sayfalı) yüklenirken hata oluştu")
        log_error(str(e))
        try:
            QMessageBox.critical(None, "Hata", f"Veriler yüklenirken hata oluştu:\n{e}")
        except Exception:
            pass
        return 0


def export_filtered_to_csv(filepath: str, global_search: str, col_filters: dict):
    try:
        where_sql, params = _build_where_and_params(global_search, col_filters)
        sql_all = f"""
            SELECT
                u.id,
                u.urun_adi,
                COALESCE(u.urun_tipi, '')      AS urun_tipi,
                COALESCE(u.barkod, '')         AS barkod,
                COALESCE(u.miktar, 0)          AS miktar,
                COALESCE(u.miktar_turu, '')    AS miktar_turu,
                COALESCE(u.minimum_seviye, 0)  AS min_seviye,
                COALESCE(u.kime_ait, '')       AS kime_ait,
                COALESCE(u.eklenme_tarihi, '') AS eklenme_tarihi
            FROM urunler u
            {where_sql}
            ORDER BY u.id DESC
        """
        with closing(sqlite3.connect(DB_PATH, timeout=20)) as conn, closing(conn.cursor()) as cur:
            cur.execute("PRAGMA busy_timeout = 15000;")
            rows = cur.execute(sql_all, params).fetchall()

        with open(filepath, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["ID","Ürün Adı","Ürün Tipi","Barkod","Miktar","Miktar Türü","Minimum Seviye","Kime Ait","Eklenme Tarihi"])
            writer.writerows(rows)

        log_info(f"CSV dışa aktar: {len(rows)} satır yazıldı → {filepath}")

    except Exception as e:
        log_error(f"CSV dışa aktar hata: {e}")
        try:
            QMessageBox.critical(None, "Hata", f"CSV dışa aktarılırken hata oluştu:\n{e}")
        except Exception:
            pass


# --- Minimum altı ürünleri listele ---
def minimum_alti_urunleri_goster(table_widget) -> int:
    try:
        sql = """
            SELECT
                u.id,
                u.urun_adi,
                COALESCE(u.urun_tipi, '')      AS urun_tipi,
                COALESCE(u.barkod, '')         AS barkod,
                COALESCE(u.miktar, 0)          AS miktar,
                COALESCE(u.miktar_turu, '')    AS miktar_turu,
                COALESCE(u.minimum_seviye, 0)  AS min_seviye,
                COALESCE(u.kime_ait, '')       AS kime_ait,
                COALESCE(u.eklenme_tarihi, '') AS eklenme_tarihi
            FROM urunler u
            WHERE COALESCE(u.miktar, 0) < COALESCE(u.minimum_seviye, 0)
            ORDER BY u.id DESC
        """
        with closing(sqlite3.connect(DB_PATH, timeout=10)) as conn, closing(conn.cursor()) as cur:
            cur.execute("PRAGMA busy_timeout = 8000;")
            rows = cur.execute(sql).fetchall()

        _populate_table_safe(table_widget, rows)
        log_info(f"Minimum altı ürünler yüklendi | {len(rows)} kayıt")
        return len(rows)

    except Exception as e:
        log_error("Minimum altı ürünler yüklenirken hata oluştu")
        log_error(str(e))
        try:
            QMessageBox.critical(None, "Hata", f"Minimum altı ürünler yüklenirken hata oluştu:\n{e}")
        except Exception:
            pass
        return 0
