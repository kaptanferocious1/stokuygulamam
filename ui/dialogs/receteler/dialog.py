from PyQt5.QtWidgets import QDialog, QVBoxLayout, QTabWidget, QLabel
from .recete_core import ensure_schema_and_migrate
from .yenirecete import YeniReceteTab
from .receteduzenle import ReceteDuzenleTab
from .recetelistesi import ReceteListesiTab

class RecetelerDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Reçeteler (Bitmiş Ürünler)")
        self.resize(900, 600)

        ensure_schema_and_migrate()

        lay = QVBoxLayout(self)
        self.banner = QLabel("")  # istersen burada bir yönlendirici metin kullanırız
        self.banner.setVisible(False)
        lay.addWidget(self.banner)

        self.tabs = QTabWidget()
        lay.addWidget(self.tabs)

        self.tab_yeni = YeniReceteTab()
        self.tab_duzenle = ReceteDuzenleTab()
        self.tab_liste = ReceteListesiTab()

        self.tabs.addTab(self.tab_yeni, "Yeni Reçete")
        self.tabs.addTab(self.tab_duzenle, "Reçete Düzenle")
        self.tabs.addTab(self.tab_liste, "Reçete Listesi")
