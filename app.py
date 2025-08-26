# main.py
import sys
import os
from PyQt5.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QTableWidget, QHeaderView, QAbstractItemView,
    QComboBox, QLineEdit, QShortcut, QFrame
)
from PyQt5.QtGui import QFont, QKeySequence
from PyQt5.QtCore import Qt, QTimer

from ui.pages.main_window import MainWindow
from core.utils.theme import init_theme, set_accent  # << eklendi
from core.utils.logger import log_info, log_error
from core.db.migrations import veritabani_guncelle
from ui.widgets.ui_helpers import (
    verileri_yukle_paged,
    minimum_alti_urunleri_goster,
    install_global_table_defaults,
)
from ui.widgets.header_filters import HeaderFiltersController
from ui.dialogs.receteler.dialog import RecetelerDialog
from core.services.export_manager import ExportManager
from button_handlers import (
    yeni_urun_ekle_handler,
    urun_guncelle_handler,
    urun_sil_handler,
    stok_giris_cikis_handler,
    uretim_baslat_handler,
    stok_hareketleri_goster_handler
)

class UrunlerPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)

        self.page = 1
        self.page_size = 100
        self.total = 0

        # header_filters güvenli başlangıç
        self.header_filters = None

        # Debounce arama
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(250)
        self._search_timer.timeout.connect(self._do_load)

        self.init_ui()
        self._init_shortcuts()

    def init_ui(self):
        root = QVBoxLayout(self)

        baslik = QLabel("🧴 STOK LİSTESİ")
        baslik.setFont(QFont("Arial", 16, QFont.Bold))
        baslik.setAlignment(Qt.AlignCenter)
        root.addWidget(baslik)

        # Üst bar
        topbar = QHBoxLayout()
        self.arama_kutusu = QLineEdit()
        self.arama_kutusu.setObjectName("SearchField")
        self.arama_kutusu.setPlaceholderText("🔍 Ürün adı veya barkod ile ara (Ctrl+F)")
        self.arama_kutusu.textChanged.connect(self._search_changed)
        topbar.addWidget(self.arama_kutusu, stretch=1)

        self.page_size_box = QComboBox()
        self.page_size_box.addItems(["50", "100", "200", "500", "1000"])
        self.page_size_box.setCurrentText(str(self.page_size))
        self.page_size_box.currentTextChanged.connect(self._page_size_changed)
        topbar.addWidget(QLabel("Sayfa Boyutu:"))
        topbar.addWidget(self.page_size_box)

        # Kart görünümü
        card = QFrame()
        card.setObjectName("Card")
        card_layout = QVBoxLayout(card)

        # TABLO
        self.table = QTableWidget()
        self.table.setColumnCount(9)
        self.table.setHorizontalHeaderLabels([
            "ID", "Ürün Adı", "Ürün Tipi", "Barkod", "Miktar",
            "Miktar Türü", "Minimum Seviye", "Kime Ait", "Eklenme Tarihi"
        ])
        self.table.setSortingEnabled(True)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)

        try:
            self.table.setTextElideMode(Qt.ElideNone)
        except Exception:
            pass
        self.table.setWordWrap(True)
        vh = self.table.verticalHeader()
        vh.setSectionResizeMode(QHeaderView.ResizeToContents)
        vh.setMinimumSectionSize(24)

        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setAlternatingRowColors(True)

        header = self.table.horizontalHeader()
        try:
            header.setDefaultAlignment(Qt.AlignCenter)
        except Exception:
            pass
        for c in range(self.table.columnCount()):
            hi = self.table.horizontalHeaderItem(c)
            if hi:
                hi.setTextAlignment(Qt.AlignCenter)

        # Export butonu (tablo oluşturulduktan sonra)
        btn_export = ExportManager.create_export_button(self.table, title="Stok Listesi", parent=self)
        if btn_export is None:
            btn_export = QPushButton("Dışa Aktar")
        btn_export.setObjectName("Secondary")
        topbar.addWidget(btn_export)

        card_layout.addLayout(topbar)
        card_layout.addWidget(self.table, stretch=1)
        root.addWidget(card, stretch=1)

        # Header filters kurulumu
        try:
            self.header_filters = HeaderFiltersController(self.table, on_change=self._filters_changed)
        except Exception as e:
            self.header_filters = None
            log_error(f"HeaderFilters init hata: {e}")

        # 1. Satır Butonlar
        btn_layout1 = QHBoxLayout()
        btn_yenile = QPushButton("🔄 Listeyi Yenile (F5)")
        btn_yenile.setObjectName("Secondary")
        btn_yenile.clicked.connect(self._do_load)
        btn_ekle = QPushButton("➕ Yeni Ürün Ekle (Ctrl+N)")
        btn_guncelle = QPushButton("✏️ Ürünü Güncelle (Enter)")
        btn_sil = QPushButton("🗑 Ürünü Sil (Del)")
        btn_sil.setObjectName("Danger")
        btn_sil.clicked.connect(self._on_urun_sil)
        btn_stok = QPushButton("📦 Stok Giriş / Çıkış (Ctrl+G)")
        btn_recete = QPushButton("📒 Reçeteler")
        btn_recete.setObjectName("Secondary")
        btn_uretim = QPushButton("🏭 Üretimi Başlat")

        btn_ekle.clicked.connect(self._on_yeni_urun_ekle)
        btn_guncelle.clicked.connect(self._on_urun_guncelle)
        btn_stok.clicked.connect(self._on_stok_giris_cikis)
        btn_recete.clicked.connect(self.ac_receteler)
        btn_uretim.clicked.connect(self._on_uretim_baslat)

        for btn in [btn_yenile, btn_ekle, btn_guncelle, btn_sil, btn_stok, btn_recete, btn_uretim]:
            btn_layout1.addWidget(btn)

        # 2. Satır Butonlar
        btn_layout2 = QHBoxLayout()
        btn_filt_min = QPushButton("⚠️ Minimum Altı Ürünler (Ctrl+L)")
        btn_filt_min.setObjectName("Secondary")
        btn_filt_min.clicked.connect(lambda: minimum_alti_urunleri_goster(self.table))
        btn_yedek = QPushButton("💾 Yedek Al")
        btn_yedek.setObjectName("Secondary")
        btn_hareket = QPushButton("📈 Hareket Geçmişi")
        btn_hareket.clicked.connect(lambda: stok_hareketleri_goster_handler(self))

        btn_layout2.addWidget(btn_filt_min)
        btn_layout2.addWidget(btn_yedek)
        btn_layout2.addWidget(btn_hareket)

        # Pager
        pager = QHBoxLayout()
        self.lbl_info = QLabel("0 kayıt")
        self.btn_first = QPushButton("⏮ İlk")
        self.btn_prev  = QPushButton("◀ Önceki")
        self.btn_next  = QPushButton("Sonraki ▶")
        self.btn_last  = QPushButton("Son ⏭")

        self.btn_first.setObjectName("Secondary")
        self.btn_prev.setObjectName("Secondary")
        self.btn_next.setObjectName("Secondary")
        self.btn_last.setObjectName("Secondary")

        self.btn_first.clicked.connect(self._go_first)
        self.btn_prev.clicked.connect(self._go_prev)
        self.btn_next.clicked.connect(self._go_next)
        self.btn_last.clicked.connect(self._go_last)

        for w in [self.btn_first, self.btn_prev, self.lbl_info, self.btn_next, self.btn_last]:
            pager.addWidget(w)

        root.addLayout(btn_layout1)
        root.addLayout(btn_layout2)
        root.addLayout(pager)

        QTimer.singleShot(0, self._do_load)

    def _fix_date_column_width(self):
        date_col = 8
        header = self.table.horizontalHeader()
        try:
            header.setSectionResizeMode(date_col, QHeaderView.ResizeToContents)
        except Exception:
            pass
        fm = self.table.fontMetrics()
        min_w = fm.horizontalAdvance("00.00.0000 00:00") + 28
        self.table.setColumnWidth(date_col, min_w)
        try:
            header.setMinimumSectionSize(24)
        except Exception:
            pass

        def _ensure_date_width():
            try:
                self.table.resizeColumnToContents(date_col)
                if self.table.columnWidth(date_col) < min_w:
                    self.table.setColumnWidth(date_col, min_w)
            except Exception:
                pass

        self._ensure_date_width = _ensure_date_width
        QTimer.singleShot(0, _ensure_date_width)

    def _init_shortcuts(self):
        QShortcut(QKeySequence("Ctrl+N"), self, activated=self._on_yeni_urun_ekle)
        QShortcut(QKeySequence("Delete"), self, activated=self._on_urun_sil)
        QShortcut(QKeySequence("Return"), self, activated=self._on_urun_guncelle)
        QShortcut(QKeySequence("Ctrl+F"), self, activated=lambda: self.arama_kutusu.setFocus())
        QShortcut(QKeySequence("F5"), self, activated=self._do_load)
        QShortcut(QKeySequence("Ctrl+L"), self, activated=lambda: minimum_alti_urunleri_goster(self.table))
        QShortcut(QKeySequence("Alt+Left"), self, activated=self._go_prev)
        QShortcut(QKeySequence("Alt+Right"), self, activated=self._go_next)

    def _after_data_change(self):
        try:
            if self.header_filters:
                self.header_filters.refresh_options()
        except Exception as e:
            log_error(f"header_filters.refresh_options hata: {e}")
        self._do_load()

    # Button handlers
    def _on_yeni_urun_ekle(self):
        yeni_urun_ekle_handler(self)
        self._after_data_change()
    def _on_urun_guncelle(self):
        urun_guncelle_handler(self)
        self._after_data_change()
    def _on_urun_sil(self):
        urun_sil_handler(self)
        self._after_data_change()
    def _on_stok_giris_cikis(self):
        stok_giris_cikis_handler(self)
        self._after_data_change()
    def _on_uretim_baslat(self):
        uretim_baslat_handler(self)
        self._after_data_change()

    def ac_receteler(self):
        dlg = RecetelerDialog(self)
        dlg.exec_()

    def _collect_column_filters(self):
        return self.header_filters.collect_filters() if self.header_filters else {}

    def _update_pager_label(self):
        total_pages = max(1, (self.total + self.page_size - 1) // self.page_size)
        self.page = max(1, min(self.page, total_pages))
        self.lbl_info.setText(f"Sayfa {self.page}/{total_pages} • Toplam {self.total} kayıt")
        self.btn_first.setEnabled(self.page > 1)
        self.btn_prev.setEnabled(self.page > 1)
        self.btn_next.setEnabled(self.page < total_pages)
        self.btn_last.setEnabled(self.page < total_pages)

    def _search_changed(self, _=None):
        self.page = 1
        self._search_timer.start()
    def _filters_changed(self, _=None):
        self.page = 1
        self._search_timer.start()
    def _page_size_changed(self, text):
        try:
            self.page_size = int(text)
        except Exception:
            self.page_size = 100
        self.page = 1
        self._do_load()

    def _go_first(self): self.page = 1; self._do_load()
    def _go_prev(self):  self.page = max(1, self.page - 1); self._do_load()
    def _go_next(self):
        if self.total > self.page * self.page_size:
            self.page += 1
        self._do_load()
    def _go_last(self):
        if self.total > 0:
            self.page = max(1, (self.total + self.page_size - 1) // self.page_size)
        self._do_load()

    def _do_load(self):
        prev_sort = self.table.isSortingEnabled()
        self.table.setSortingEnabled(False)
        try:
            total = verileri_yukle_paged(
                table_widget=self.table,
                global_search=self.arama_kutusu.text(),
                col_filters=self._collect_column_filters(),
                page=self.page,
                page_size=self.page_size
            )
            self.total = total
            self._update_pager_label()
            if hasattr(self, "_ensure_date_width"):
                QTimer.singleShot(0, self._ensure_date_width)
        finally:
            self.table.setSortingEnabled(prev_sort)

APP_NAME = "StokUygulamam"
ORG_NAME = "YourCompany"
APP_ID   = f"{ORG_NAME}.{APP_NAME}"

def set_windows_app_id():
    if sys.platform.startswith("win"):
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except Exception:
            pass

def attach_pages(win: MainWindow):
    page = UrunlerPage(win)

    if hasattr(win, "content"):
        idx_target = 1
        try:
            if hasattr(win, "page_urunler") and win.page_urunler is not None:
                old = win.page_urunler
                old_index = win.content.indexOf(old)
                if old_index != -1:
                    win.content.removeWidget(old)
                    old.deleteLater()
                win.page_urunler = page
                win.content.insertWidget(idx_target, page)
            else:
                win.content.insertWidget(idx_target, page)
                win.page_urunler = page
        except Exception:
            win.content.addWidget(page)
            win.page_urunler = page
    else:
        win.setCentralWidget(page)
        win.page_urunler = page

    try:
        win.content.setCurrentWidget(page)
    except Exception:
        pass

def main():
    set_windows_app_id()

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(ORG_NAME)

    # Tema + Accent
    try:
        init_theme(app)
        set_accent(app, "emerald")  # << varsayılan rengi buradan seç: blue/emerald/purple/rose/orange
        log_info("QSS tema uygulandı.")
    except Exception as e:
        log_error(f"QSS tema uygulanamadı: {e}")

    # DB migration/update
    try:
        veritabani_guncelle()
    except Exception as e:
        log_error(f"Veritabanı güncelleme hatası: {e}")

    # Export yapılandırması
    ExportManager.configure(
        company={
            "name": "REVOLA EXPERT KOZMETİK İMALAT VE PAZ. LTD. ŞTİ.",
            "address": "Gökevler Mah. 563. Sk. Pasiad Sitesi No: 3-5I Esenyurt/İSTANBUL",
            "phone": "0546 660 28 69",
            "email": "revolakozmetik@outlook.com",
            "web": "https://revolaexpert.com",
        },
        logo_path=os.path.join("assets", "images", "logo.png"),
        footer_text="Bu rapor otomatik olarak REVOLA EXPERT sistemi tarafından oluşturulmuştur."
    )

    # UI varsayılanları
    install_global_table_defaults(app)

    # Ana pencere
    win = MainWindow()
    attach_pages(win)
    win.show()

    sys.exit(app.exec_())

if __name__ == "__main__":
    main()
