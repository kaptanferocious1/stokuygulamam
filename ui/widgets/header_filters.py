# header_filters.py
# Sütun başlıklarının yanına küçük bir "aşağı ok" koyup filtre menüsü açar.

import sqlite3
from contextlib import closing

from PyQt5.QtCore import Qt, QEvent, QObject
from PyQt5.QtWidgets import QToolButton, QMenu, QAction, QHeaderView

try:
    from core.utils.config import DB_PATH as _DB_PATH
    DB_PATH = _DB_PATH
except Exception:
    DB_PATH = "stok.db"

try:
    from core.utils.logger import log_info, log_error
except Exception:
    def log_info(*a, **k): pass
    def log_error(*a, **k): pass


def _load_distinct_options():
    """Dropdown menüler için distinct değerleri çeker."""
    try:
        with closing(sqlite3.connect(DB_PATH, timeout=10)) as conn, closing(conn.cursor()) as cur:
            cur.execute("PRAGMA busy_timeout = 8000;")

            def _fetch(sql):
                rows = cur.execute(sql).fetchall()
                vals = [(row[0] or "").strip() for row in rows]
                return [v for v in vals if v]

            urun_tipi   = _fetch("SELECT DISTINCT TRIM(COALESCE(urun_tipi,'')) FROM urunler ORDER BY 1 COLLATE NOCASE;")
            miktar_turu = _fetch("SELECT DISTINCT TRIM(COALESCE(miktar_turu,'')) FROM urunler ORDER BY 1 COLLATE NOCASE;")
            kime_ait    = _fetch("SELECT DISTINCT TRIM(COALESCE(kime_ait,'')) FROM urunler ORDER BY 1 COLLATE NOCASE;")
            eklenme_ay  = _fetch("""
                WITH t AS (
                    SELECT substr(COALESCE(eklenme_tarihi,''),1,7) AS ym FROM urunler
                )
                SELECT DISTINCT ym FROM t WHERE ym <> '' ORDER BY ym DESC;
            """)

        return {
            "urun_tipi": urun_tipi,
            "miktar_turu": miktar_turu,
            "kime_ait": kime_ait,
            "eklenme_tarihi": eklenme_ay,  # YYYY-MM
        }
    except Exception as e:
        log_error(f"_load_distinct_options hata: {e}")
        return {"urun_tipi": [], "miktar_turu": [], "kime_ait": [], "eklenme_tarihi": []}


class HeaderFiltersController(QObject):
    """
    QTableWidget'in yatay başlığının içine küçük ok butonları yerleştirir.
    Ok'a basınca ilgili sütun için filtre menüsü açılır.
    """

    # 0 ID | 1 Ürün Adı | 2 Ürün Tipi | 3 Barkod | 4 Miktar | 5 Miktar Türü | 6 Min | 7 Kime Ait | 8 Eklenme Tarihi
    SECTION_MAP = {
        2: ("urun_tipi", "Ürün Tipi"),
        5: ("miktar_turu", "Miktar Türü"),
        7: ("kime_ait", "Kime Ait"),
        8: ("eklenme_tarihi", "Eklenme (YYYY-MM)"),
    }

    def __init__(self, table_widget, on_change):
        super().__init__(table_widget)  # QObject init + parent ata
        self.table = table_widget
        self.header: QHeaderView = self.table.horizontalHeader()
        self.on_change = on_change
        self.selections = {k: "" for k, _ in self.SECTION_MAP.values()}
        self.buttons = {}
        self.menus = {}
        self._install()

    # --- Public API ---
    def collect_filters(self) -> dict:
        """ui_helpers._build_where_and_params ile uyumlu sözlük döndürür."""
        return {
            "id": "",
            "urun_adi": "",
            "urun_tipi": self.selections.get("urun_tipi", ""),
            "barkod": "",
            "miktar": "",
            "miktar_turu": self.selections.get("miktar_turu", ""),
            "minimum_seviye": "",
            "kime_ait": self.selections.get("kime_ait", ""),
            "eklenme_tarihi": self.selections.get("eklenme_tarihi", ""),
        }

    def refresh_options(self):
        """Menü seçeneklerini DB'den yeniden yükler; mevcut seçim korunur."""
        opts = _load_distinct_options()
        for section, (key, title) in self.SECTION_MAP.items():
            self._rebuild_menu(section, key, title, opts.get(key, []))

    # --- Internal ---
    def _install(self):
        # Ok butonlarını oluştur
        for section, (key, title) in self.SECTION_MAP.items():
            btn = QToolButton(self.header)
            btn.setAutoRaise(True)
            btn.setArrowType(Qt.DownArrow)
            btn.setFixedSize(16, 16)
            btn.setToolTip(f"{title} filtresi")
            btn.setPopupMode(QToolButton.InstantPopup)
            self.buttons[section] = btn

        # Sinyaller: header değişince butonları yeniden konumlandır
        self.header.sectionResized.connect(self._reposition_all)
        self.header.sectionMoved.connect(self._reposition_all)
        self.header.geometriesChanged.connect(self._reposition_all)

        # Header ve viewport olaylarını dinlemek için event filter kur
        self.header.installEventFilter(self)
        self.table.viewport().installEventFilter(self)

        # İlk menü yükleme + ilk konumlandırma
        self.refresh_options()
        self._reposition_all()

    def eventFilter(self, obj, event):
        if event.type() in (QEvent.Resize, QEvent.Move):
            self._reposition_all()
        return False

    def _rebuild_menu(self, section, key, title, items):
        menu = QMenu(self.header)

        # Hepsi
        act_all = QAction("— Hepsi —", menu)
        act_all.setCheckable(True)
        act_all.setChecked(self.selections.get(key, "") == "")
        act_all.triggered.connect(lambda _=None, k=key: self._set_selection(k, ""))
        menu.addAction(act_all)

        if items:
            menu.addSeparator()

        # Seçenekler
        for it in items:
            act = QAction(it, menu)
            act.setCheckable(True)
            act.setChecked(self.selections.get(key, "") == it)
            # it değerini lambda'ya varsayılan argümanla bağla (closure güvenli)
            act.triggered.connect(lambda _=None, k=key, v=it: self._set_selection(k, v))
            menu.addAction(act)

        self.menus[section] = menu
        self.buttons[section].setMenu(menu)

    def _set_selection(self, key, value):
        self.selections[key] = value
        try:
            self.on_change()
        except Exception as e:
            log_error(f"header on_change hata: {e}")

        # Menü işaretlerini güncelle (tek seçim davranışı)
        for section, (k, _) in self.SECTION_MAP.items():
            if k != key:
                continue
            menu = self.menus.get(section)
            if not menu:
                continue
            for act in menu.actions():
                if act.isSeparator():
                    continue
                if act.text() == "— Hepsi —":
                    act.setChecked(value == "")
                else:
                    act.setChecked(act.text() == value)

    def _reposition_all(self, *args):
        """Ok butonlarını başlık hücresinin sağ içine hizala."""
        h = self.header.height()
        for section, btn in self.buttons.items():
            try:
                x = self.header.sectionViewportPosition(section)
                w = self.header.sectionSize(section)
            except Exception:
                continue
            bx = x + max(0, w - btn.width() - 6)  # sağ iç tarafa hizala
            by = (h - btn.height()) // 2
            btn.move(bx, by)
            btn.raise_()
            btn.show()
