from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtGui import QFont, QPainter, QPen, QColor
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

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

class PriceWindow(QWidget):
    def __init__(self) -> None:
        super().__init__()

        self.setFixedSize(320, 240)
        self.setObjectName("priceWindow")
        self._setup_ui()

    def _setup_ui(self) -> None:
        self.setStyleSheet("background-color: black;")

        main_layout = QVBoxLayout()
        main_layout.setContentsMargins(8, 6, 8, 6)
        main_layout.setSpacing(6)
        self.setLayout(main_layout)

        top_bar = self._build_top_bar()
        main_layout.addLayout(top_bar)

        self.price_circle = self._build_price_circle()
        main_layout.addWidget(self.price_circle, alignment=Qt.AlignHCenter)

        main_layout.addSpacing(8)

        info_row = self._build_info_row()
        main_layout.addLayout(info_row)

        bottom_row = self._build_bottom_row()
        main_layout.addLayout(bottom_row)

    def _build_top_bar(self) -> QHBoxLayout:
        layout = QHBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        self.wifi_icon = WifiIcon()
        self.battery_icon = BatteryIcon()

        self.settings_button = QPushButton("⚙")
        self.settings_button.setCursor(Qt.PointingHandCursor)
        self.settings_button.setFlat(True)
        self.settings_button.setStyleSheet(
            """
            QPushButton {
                color: white;
                background: transparent;
                border: none;
                font-size: 18px;
                padding: 0px;
            }
            QPushButton:hover {
                color: #dddddd;
            }
            """
        )
        self.settings_button.setFixedSize(24, 24)

        layout.addWidget(self.wifi_icon, alignment=Qt.AlignLeft | Qt.AlignTop)
        layout.addWidget(self.battery_icon, alignment=Qt.AlignLeft | Qt.AlignTop)
        layout.addStretch()
        layout.addWidget(self.settings_button, alignment=Qt.AlignRight | Qt.AlignTop)

        return layout

    def _build_price_circle(self) -> QFrame:
        circle = QFrame()
        circle.setObjectName("priceCircle")
        circle.setFixedSize(170, 140)
        circle.setStyleSheet(
            """
            QFrame#priceCircle {
                background-color: #39d07a;
                border-radius: 70px;
            }
            """
        )

        layout = QVBoxLayout()
        layout.setContentsMargins(10, 16, 10, 16)
        layout.setSpacing(0)
        circle.setLayout(layout)

        self.price_label = QLabel("0.062")
        self.price_label.setAlignment(Qt.AlignCenter)
        self.price_label.setStyleSheet("color: white; background: transparent;")
        self.price_label.setFont(QFont("Arial", 30, QFont.Bold))

        self.unit_label = QLabel("€/kWh")
        self.unit_label.setAlignment(Qt.AlignCenter)
        self.unit_label.setStyleSheet("color: white; background: transparent;")
        self.unit_label.setFont(QFont("Arial", 24))

        layout.addStretch()
        layout.addWidget(self.price_label)
        layout.addWidget(self.unit_label)
        layout.addStretch()

        return circle

    def _build_info_row(self) -> QHBoxLayout:
        layout = QHBoxLayout()
        layout.setContentsMargins(18, 0, 18, 0)
        layout.setSpacing(8)

        self.info_prefix_label = QLabel("Next Price Change:")
        self.info_prefix_label.setStyleSheet("color: white; background: transparent;")
        self.info_prefix_label.setFont(QFont("Arial", 15))

        self.info_value_label = QLabel("3 hours")
        self.info_value_label.setStyleSheet("color: #d14a4a; background: transparent;")
        self.info_value_label.setFont(QFont("Arial", 15))

        layout.addWidget(self.info_prefix_label)
        layout.addWidget(self.info_value_label)
        layout.addStretch()

        return layout

    def _build_bottom_row(self) -> QHBoxLayout:
        layout = QHBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.prev_button = QPushButton("< PREV")
        self.next_button = QPushButton("NEXT >")

        button_style = """
        QPushButton {
            color: white;
            background: transparent;
            border: none;
            font-size: 12px;
            padding: 0px;
        }
        QPushButton:hover {
            color: #dddddd;
        }
        """

        self.prev_button.setStyleSheet(button_style)
        self.next_button.setStyleSheet(button_style)

        self.prev_button.setCursor(Qt.PointingHandCursor)
        self.next_button.setCursor(Qt.PointingHandCursor)

        self.prev_button.setFixedHeight(20)
        self.next_button.setFixedHeight(20)

        layout.addWidget(self.prev_button, alignment=Qt.AlignLeft | Qt.AlignBottom)
        layout.addStretch()
        layout.addWidget(self.next_button, alignment=Qt.AlignRight | Qt.AlignBottom)

        return layout

    def update_price_window(
        self,
        current_omie_price: str,
        current_erse_color: str,
        upcoming_sub_label: str,
    ) -> None:
        self.price_label.setText(current_omie_price)
        self._set_circle_color(current_erse_color)
        self._set_upcoming_label(upcoming_sub_label)

    def _set_circle_color(self, color_name: str) -> None:
        color_map = {
            "green": "#39d07a",
            "yellow": "#d9c43b",
            "red": "#d14a4a",
            "blue": "#4a90e2",
        }

        color = color_map.get(color_name.lower(), "#39d07a")

        self.price_circle.setStyleSheet(
            f"""
            QFrame#priceCircle {{
                background-color: {color};
                border-radius: 70px;
            }}
            """
        )

    def _set_upcoming_label(self, text: str) -> None:
        if ":" in text:
            left, right = text.split(":", 1)
            self.info_prefix_label.setText(left.strip() + ":")
            self.info_value_label.setText(right.strip())
        else:
            self.info_prefix_label.setText(text)
            self.info_value_label.setText("")