from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtGui import QPainter, QPen, QColor
from PySide6.QtWidgets import QWidget


class WifiIcon(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setFixedSize(18, 14)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        pen = QPen(QColor("white"))
        pen.setWidthF(1.6)
        painter.setPen(pen)

        w = self.width()
        h = self.height()
        cx = w / 2

        painter.drawArc(QRectF(cx - 7, h - 11, 14, 14), 35 * 16, 110 * 16)
        painter.drawArc(QRectF(cx - 4.8, h - 8.6, 9.6, 9.6), 35 * 16, 110 * 16)
        painter.drawArc(QRectF(cx - 2.4, h - 6.2, 4.8, 4.8), 35 * 16, 110 * 16)

        painter.setBrush(QColor("white"))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QPointF(cx, h - 2.3), 1.6, 1.6)


class BatteryIcon(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setFixedSize(18, 14)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        pen = QPen(QColor("white"))
        pen.setWidthF(1.4)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)

        body = QRectF(2, 3, 11.5, 8)
        tip = QRectF(13.8, 5.2, 2.2, 3.6)

        painter.drawRoundedRect(body, 1.2, 1.2)
        painter.drawRect(tip)

        painter.fillRect(QRectF(3.4, 4.4, 6.5, 5.2), QColor("white"))