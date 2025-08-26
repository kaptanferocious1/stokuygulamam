# ui/pages/main_window.py
from PyQt5.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QFrame, QPushButton,
    QLabel, QLineEdit, QSizePolicy, QButtonGroup
)
from PyQt5.QtCore import Qt, QEasingCurve, QPropertyAnimation, QObject, QEvent
from PyQt5.QtGui import QFont
from PyQt5.QtWidgets import QGraphicsDropShadowEffect

from ui.widgets.animated_stack import AnimatedStackedWidget
from ui.dialogs.theme_settings import ThemeSettingsDialog
from core.utils.theme import apply_preset_theme, apply_mode_or_preset
from PyQt5.QtCore import QSettings

class _CardHoverFilter(QObject):
    def eventFilter(self, obj, ev):
        if isinstance(obj, QFrame) and obj.objectName() == "Card" and obj.graphicsEffect():
            eff = obj.graphicsEffect()
            if ev.type() == QEvent.Enter:
                try: eff.setBlurRadius(30); eff.setOffset(0, 12)
                except Exception: pass
            elif ev.type() == QEvent.Leave:
                try: eff.setBlurRadius(24); eff.setOffset(0, 8)
                except Exception: pass
        return False

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Stok Uygulamam — Nova Pro")
        self.resize(1300, 800)

        # ---- Kök
        root = QWidget(self); self.setCentralWidget(root)
        root_lay = QVBoxLayout(root); root_lay.setContentsMargins(0,0,0,0); root_lay.setSpacing(0)

        # ---- Topbar
        self.topbar = QFrame(); self.topbar.setObjectName("Topbar"); self.topbar.setFixedHeight(56)
        top_lay = QHBoxLayout(self.topbar); top_lay.setContentsMargins(12,6,12,6); top_lay.setSpacing(10)

        self.btn_menu = QPushButton("☰"); self.btn_menu.setObjectName("Secondary"); self.btn_menu.setFixedWidth(44)
        self.btn_menu.clicked.connect(self.toggle_sidebar)

        self.lbl_title = QLabel("Stok Yönetim Paneli"); self.lbl_title.setObjectName("AppTitle")

        top_lay.addWidget(self.btn_menu); top_lay.addWidget(self.lbl_title); top_lay.addStretch(1)

        self.search = QLineEdit(); self.search.setObjectName("SearchField")
        self.search.setPlaceholderText("Ara (ürün, barkod, hareket...)"); self.search.setFixedWidth(340)
        top_lay.addWidget(self.search)

        self.btn_theme = QPushButton("🎨 Tema"); self.btn_theme.setObjectName("Secondary")
        self.btn_theme.clicked.connect(self.open_theme_dialog)
        top_lay.addWidget(self.btn_theme)

        self.btn_action = QPushButton("Yeni Ürün"); self.btn_action.setObjectName("Secondary")
        top_lay.addWidget(self.btn_action)

        root_lay.addWidget(self.topbar)

        # ---- Orta
        middle = QFrame()
        mid_lay = QHBoxLayout(middle); mid_lay.setContentsMargins(0,0,0,0); mid_lay.setSpacing(0)

        # Sidebar
        self.sidebar = QFrame(); self.sidebar.setObjectName("Sidebar")
        self.sidebar.setMinimumWidth(240); self.sidebar.setMaximumWidth(16777215)
        sb_lay = QVBoxLayout(self.sidebar); sb_lay.setContentsMargins(8,8,8,8); sb_lay.setSpacing(4)

        from PyQt5.QtWidgets import QSizePolicy
        title = QLabel("NOVA"); title.setObjectName("SidebarTitle"); sb_lay.addWidget(title)

        self.nav_group = QButtonGroup(self); self.nav_group.setExclusive(True)

        def make_nav(text: str):
            b = QPushButton(text); b.setObjectName("NavButton"); b.setCheckable(True)
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed); b.setMinimumHeight(38)
            sb_lay.addWidget(b); self.nav_group.addButton(b); return b

        self.btn_dashboard = make_nav("📊  Gösterge Paneli")
        self.btn_urunler   = make_nav("📦  Ürünler")
        self.btn_hareket   = make_nav("🔁  Hareketler")
        self.btn_tedarik   = make_nav("🏷️  Tedarikçiler")
        self.btn_rapor     = make_nav("📑  Raporlar")
        sb_lay.addStretch(1)

        # Content (animasyonlu)
        self.content = AnimatedStackedWidget()
        self.page_dashboard = self._make_card_page("Gösterge Paneli")
        self.page_urunler   = self._make_card_page("Ürünler")
        self.page_hareket   = self._make_card_page("Hareketler")
        self.page_tedarik   = self._make_card_page("Tedarikçiler")
        self.page_rapor     = self._make_card_page("Raporlar")

        self.content.addWidget(self.page_dashboard)  # 0
        self.content.addWidget(self.page_urunler)    # 1
        self.content.addWidget(self.page_hareket)    # 2
        self.content.addWidget(self.page_tedarik)    # 3
        self.content.addWidget(self.page_rapor)      # 4

        mid_lay.addWidget(self.sidebar); mid_lay.addWidget(self.content)
        root_lay.addWidget(middle)

        # Nav davranışları
        self.btn_dashboard.setChecked(True)
        self.btn_dashboard.clicked.connect(lambda: self.content.setCurrentIndexAnimated(0))
        self.btn_urunler.clicked.connect(  lambda: self.content.setCurrentIndexAnimated(1))
        self.btn_hareket.clicked.connect(  lambda: self.content.setCurrentIndexAnimated(2))
        self.btn_tedarik.clicked.connect(  lambda: self.content.setCurrentIndexAnimated(3))
        self.btn_rapor.clicked.connect(    lambda: self.content.setCurrentIndexAnimated(4))

        # Sidebar animasyonu
        self._sidebar_expanded = True
        self._anim = QPropertyAnimation(self.sidebar, b"minimumWidth", self)
        self._anim.setDuration(220); self._anim.setEasingCurve(QEasingCurve.OutCubic)

        # Gölge + hover
        for p in [self.page_dashboard, self.page_urunler, self.page_hareket, self.page_tedarik, self.page_rapor]:
            self._attach_drop_shadow(p)
        self._hover_filter = _CardHoverFilter(self)
        for p in [self.page_dashboard, self.page_urunler, self.page_hareket, self.page_tedarik, self.page_rapor]:
            for child in p.findChildren(QFrame, "Card"):
                child.installEventFilter(self._hover_filter)

        # Açılışta kayıtlı temayı uygula
        self._apply_saved_theme()

    # ---- helpers
    def _apply_saved_theme(self):
        from PyQt5.QtWidgets import QApplication
        s = QSettings()
        # Hem 'theme/mode' hem 'theme/simple' desteklenir (dark/normal/light da olabilir)
        key = (s.value("theme/mode") or s.value("theme/simple") or "sand_beige")
        apply_mode_or_preset(QApplication.instance(), str(key))

    def apply_theme_choice(self, preset_or_simple: str):
        """
        Menüler/diyalog 'dark'/'normal'/'light' ya da preset adı gönderebilir.
        Anında uygular ve iki anahtara da kaydeder.
        """
        from PyQt5.QtWidgets import QApplication
        key = (preset_or_simple or "sand_beige")
        apply_mode_or_preset(QApplication.instance(), key)
        s = QSettings()
        s.setValue("theme/mode", key)
        # basit modlardan biriyse ayrıca simple anahtarına da yaz
        if str(key).lower() in ("dark", "normal", "light"):
            s.setValue("theme/simple", str(key).lower())

    def _make_card_page(self, title: str) -> QWidget:
        w = QWidget(); lay = QVBoxLayout(w); lay.setContentsMargins(16,16,16,16); lay.setSpacing(16)
        card = QFrame(); card.setObjectName("Card")
        card_lay = QVBoxLayout(card); card_lay.setContentsMargins(18,18,18,18); card_lay.setSpacing(10)
        h = QLabel(title); f = QFont(); f.setPointSize(13); f.setBold(True); h.setFont(f)
        card_lay.addWidget(h)
        info = QLabel("Bu sayfaya kendi widget’larını ekleyebilirsin.\nÖrn: Ürün tablosu, yeni ürün butonu, istatistikler vs.")
        info.setWordWrap(True); card_lay.addWidget(info)
        lay.addWidget(card); lay.addStretch(1); return w

    def _attach_drop_shadow(self, page: QWidget):
        for child in page.findChildren(QFrame, "Card"):
            eff = QGraphicsDropShadowEffect(self); eff.setBlurRadius(24); eff.setOffset(0, 8); eff.setColor(Qt.black)
            child.setGraphicsEffect(eff)

    def toggle_sidebar(self):
        self._sidebar_expanded = not self._sidebar_expanded
        start = self.sidebar.minimumWidth(); end = 240 if self._sidebar_expanded else 64
        self._anim.stop(); self._anim.setStartValue(start); self._anim.setEndValue(end); self._anim.start()

    def open_theme_dialog(self):
        """
        Tema diyalogunu açar.
        - Dialog 'themeApplied(str)' sinyalini yayıyorsa canlı uygular.
        - Aksi halde dialog kapandıktan sonra QSettings'ten okuyup uygular.
        """
        dlg = ThemeSettingsDialog(self)
        if hasattr(dlg, "themeApplied"):
            try:
                dlg.themeApplied.connect(self.apply_theme_choice)
            except Exception:
                pass

        res = dlg.exec_()

        try:
            # Dialog yalnızca kaydediyorsa kapanınca uygula
            self._apply_saved_theme()
        except Exception:
            pass
