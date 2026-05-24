import subprocess

from PySide6.QtCore import Qt, QRectF, QPointF, QTimer
from PySide6.QtGui import QPainter, QPen, QColor
from PySide6.QtWidgets import (
        QWidget,
        QLabel,
        QPushButton,
        QHBoxLayout,
)


class WifiIcon(QWidget):
        def __init__(self) -> None:
                super().__init__()
                self.setFixedSize(34, 34)

                self.wifi_connected = False

                self.timer = QTimer(self)
                self.timer.timeout.connect(self.refresh_status)
                self.timer.start(5000)

                self.refresh_status()

        def refresh_status(self) -> None:
                self.wifi_connected = self._is_wifi_connected()
                self.update()

        def _is_wifi_connected(self) -> bool:
                try:
                        result = subprocess.run(
                                [
                                        "nmcli",
                                        "-t",
                                        "-f",
                                        "active,ssid",
                                        "dev",
                                        "wifi",
                                ],
                                capture_output=True,
                                text=True,
                                check=False,
                        )

                        for line in result.stdout.splitlines():
                                if line.startswith("yes:"):
                                        return True

                        return False

                except Exception:
                        return False

        def paintEvent(self, event) -> None:
                painter = QPainter(self)
                painter.setRenderHint(QPainter.Antialiasing)

                pen = QPen(QColor("white"))
                pen.setWidthF(2.0)
                painter.setPen(pen)

                w = self.width()
                cx = w / 2

                if not self.wifi_connected:
                        self._draw_wifi_off(painter, cx)
                        return

                self._draw_wifi_signal(painter, cx)

        def _draw_wifi_signal(
                self,
                painter: QPainter,
                cx: float,
        ) -> None:

                pen = QPen(QColor("white"))
                pen.setWidthF(2.0)
                painter.setPen(pen)

                painter.drawArc(
                        QRectF(cx - 11, 8, 22, 22),
                        35 * 16,
                        110 * 16,
                )

                painter.drawArc(
                        QRectF(cx - 7, 12, 14, 14),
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
                        QPointF(cx, 26),
                        2.4,
                        2.4,
                )

        def _draw_wifi_off(
                self,
                painter: QPainter,
                cx: float,
        ) -> None:
                pen = QPen(QColor("#666666"))
                pen.setWidthF(2.0)
                painter.setPen(pen)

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

                painter.setBrush(QColor("#666666"))
                painter.setPen(Qt.NoPen)
                painter.drawEllipse(
                        QPointF(cx, 25),
                        2.0,
                        2.0,
                )

                pen = QPen(QColor("white"))
                pen.setWidthF(2.0)
                painter.setPen(pen)
                painter.drawLine(9, 9, 25, 25)


class TopBar(QWidget):
        def __init__(
                self,
                show_settings_button: bool = True,
        ) -> None:
                super().__init__()

                layout = QHBoxLayout()
                layout.setContentsMargins(4, 0, 4, 0)
                layout.setSpacing(0)
                self.setLayout(layout)

                self.wifi_icon = WifiIcon()

                self.timestamp_label = QLabel(
                        "--/--/----    --:--"
                )
                self.timestamp_label.setStyleSheet(
                        """
                        color: white;
                        background: transparent;
                        font-size: 18px;
                        font-weight: 600;
                        """
                )

                self.settings_button = QPushButton("⚙")
                self.settings_button.setCursor(Qt.PointingHandCursor)
                self.settings_button.setFlat(True)
                self.settings_button.setStyleSheet(
                        """
                        QPushButton {
                                color: white;
                                background: transparent;
                                border: none;
                                font-size: 26px;
                                padding: 0px;
                        }
                        QPushButton:hover {
                                color: #dddddd;
                        }
                        """
                )
                self.settings_button.setFixedSize(34, 34)

                layout.addWidget(
                        self.wifi_icon,
                        alignment=Qt.AlignLeft | Qt.AlignTop,
                )

                layout.addStretch()

                layout.addWidget(
                        self.timestamp_label,
                        alignment=Qt.AlignCenter,
                )

                layout.addStretch()

                if show_settings_button:
                        layout.addWidget(
                                self.settings_button,
                                alignment=Qt.AlignRight | Qt.AlignTop,
                        )
                else:
                        spacer = QWidget()
                        spacer.setFixedSize(34, 34)

                        layout.addWidget(
                                spacer,
                                alignment=Qt.AlignRight | Qt.AlignTop,
                        )

        def set_timestamp(self, timestamp: str) -> None:
                if "|" in timestamp:
                        date_part, time_part = timestamp.split("|", 1)
                        formatted = (
                                f"{date_part}    {time_part}"
                        )
                else:
                        formatted = timestamp

                self.timestamp_label.setText(formatted)