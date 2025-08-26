# ui/widgets/animated_stack.py
from PyQt5.QtWidgets import QStackedWidget, QGraphicsOpacityEffect
from PyQt5.QtCore import QPropertyAnimation, QEasingCurve

class AnimatedStackedWidget(QStackedWidget):
    def __init__(self, parent=None, duration=220):
        super().__init__(parent)
        self._duration = duration
        self._anim_out = None
        self._anim_in = None

    def setCurrentIndexAnimated(self, index: int):
        if index == self.currentIndex():
            return
        old = self.currentWidget()
        new = self.widget(index)
        if not old or not new:
            self.setCurrentIndex(index)
            return

        # Eskiyi şeffaflaştır
        eff_old = QGraphicsOpacityEffect(old)
        old.setGraphicsEffect(eff_old)
        self._anim_out = QPropertyAnimation(eff_old, b"opacity", self)
        self._anim_out.setDuration(self._duration)
        self._anim_out.setStartValue(1.0)
        self._anim_out.setEndValue(0.0)
        self._anim_out.setEasingCurve(QEasingCurve.OutCubic)

        # Yeni görünmez başlasın
        eff_new = QGraphicsOpacityEffect(new)
        new.setGraphicsEffect(eff_new)
        eff_new.setOpacity(0.0)

        def _switch():
            self.setCurrentIndex(index)
            self._anim_in = QPropertyAnimation(eff_new, b"opacity", self)
            self._anim_in.setDuration(self._duration)
            self._anim_in.setStartValue(0.0)
            self._anim_in.setEndValue(1.0)
            self._anim_in.setEasingCurve(QEasingCurve.OutCubic)
            self._anim_in.start()

        self._anim_out.finished.connect(_switch)
        self._anim_out.start()
