# ui/dialogs/theme_settings.py
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QComboBox, QSpacerItem, QSizePolicy
)
from PyQt5.QtCore import Qt
from PyQt5.QtCore import QSettings
from core.utils.theme import apply_preset_theme

MODES = ["dark", "normal", "light"]

class ThemeSettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Tema Ayarları")
        self.setModal(True)
        self.resize(420, 160)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16,16,16,16)
        lay.setSpacing(12)

        row = QHBoxLayout()
        row.addWidget(QLabel("Tema:"))
        self.cmb = QComboBox()
        self.cmb.addItems(["Dark", "Normal", "Light"])
        row.addWidget(self.cmb, 1)
        lay.addLayout(row)

        btns = QHBoxLayout()
        btns.addItem(QSpacerItem(10,10, QSizePolicy.Expanding, QSizePolicy.Minimum))
        self.btn_apply = QPushButton("Uygula")
        self.btn_save  = QPushButton("Kaydet")
        self.btn_close = QPushButton("Kapat")
        self.btn_apply.setObjectName("Secondary")
        self.btn_close.setObjectName("Secondary")
        btns.addWidget(self.btn_apply)
        btns.addWidget(self.btn_save)
        btns.addWidget(self.btn_close)
        lay.addLayout(btns)

        self.btn_apply.clicked.connect(self.apply_now)
        self.btn_save.clicked.connect(self.save_and_close)
        self.btn_close.clicked.connect(self.reject)

        self._load_settings()

    def _load_settings(self):
        s = QSettings()
        mode = (s.value("theme/mode", "dark") or "dark").lower()
        try:
            idx = MODES.index(mode)
        except ValueError:
            idx = 0
        self.cmb.setCurrentIndex(idx)

    def _current_mode(self) -> str:
        text = self.cmb.currentText().lower()
        return "dark" if text == "dark" else "normal" if text == "normal" else "light"

    def apply_now(self):
        from PyQt5.QtWidgets import QApplication
        app = QApplication.instance()
        apply_preset_theme(app, self._current_mode())

    def save_and_close(self):
        self.apply_now()
        s = QSettings()
        s.setValue("theme/mode", self._current_mode())
        self.accept()
