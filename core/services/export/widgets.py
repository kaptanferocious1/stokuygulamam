from __future__ import annotations

from PyQt5.QtWidgets import QCheckBox, QStyleOptionButton, QStyle
from PyQt5.QtGui import QPainter, QPen, QColor, QPaintEvent
from PyQt5.QtCore import QSize


class WhiteBoxCheckBox(QCheckBox):
    """Açık renk temalara uygun, kenarlıklı düz kutucuk checkbox."""

    def sizeHint(self) -> QSize:
        s = super().sizeHint()
        return QSize(max(18, s.width()), max(18, s.height()))

    def paintEvent(self, event: QPaintEvent) -> None:
        opt = QStyleOptionButton()
        self.initStyleOption(opt)
        ind_rect = self.style().subElementRect(QStyle.SE_CheckBoxIndicator, opt, self)

        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, False)
        p.setPen(QPen(QColor("#CBD5E1")))
        p.setBrush(QColor("#FFFFFF"))
        p.drawRect(ind_rect.adjusted(0, 0, -1, -1))
        p.end()

        super().paintEvent(event)
