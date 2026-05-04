from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtGui import QPainter, QPen, QColor
from PySide6.QtWidgets import QWidget


class WifiIcon(QWidget):
        def __init__(self) -> None:
                super().__init__()
                self.setFixedSize(34, 34)

        def paintEvent(self, event) -> None:
                painter = QPainter(self)
                painter.setRenderHint(QPainter.Antialiasing)

                pen = QPen(QColor("white"))
                pen.setWidthF(2.0)
                painter.setPen(pen)

                w = self.width()
                h = self.height()
                cx = w / 2

                painter.drawArc(
                        QRectF(cx - 9, 10, 18, 18),
                        35 * 16,
                        110 * 16,
                )
                painter.drawArc(
                        QRectF(cx - 6, 13, 12, 12),
                        35 * 16,
                        110 * 16,
                )
                painter.drawArc(
                        QRectF(cx - 3, 16, 6, 6),
                        35 * 16,
                        110 * 16,
                )

                painter.setBrush(QColor("white"))
                painter.setPen(Qt.NoPen)
                painter.drawEllipse(
                        QPointF(cx, 25),
                        2.0,
                        2.0,
                )


class BatteryIcon(QWidget):
        def __init__(self) -> None:
                super().__init__()
                self.setFixedSize(34, 34)

        def paintEvent(self, event) -> None:
                painter = QPainter(self)
                painter.setRenderHint(QPainter.Antialiasing)

                pen = QPen(QColor("white"))
                pen.setWidthF(1.8)
                painter.setPen(pen)
                painter.setBrush(Qt.NoBrush)

                body = QRectF(7, 11, 16, 10)
                tip = QRectF(23.5, 14, 3, 4)

                painter.drawRoundedRect(body, 1.5, 1.5)
                painter.drawRect(tip)

                painter.fillRect(
                        QRectF(9, 13, 8.5, 6),
                        QColor("white"),
                )