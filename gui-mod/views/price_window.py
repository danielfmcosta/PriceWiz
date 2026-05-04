from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
        QFrame,
        QHBoxLayout,
        QLabel,
        QPushButton,
        QVBoxLayout,
        QWidget,
)

from views.components.top_bar import WifiIcon, BatteryIcon


class PriceWindow(QWidget):
        def __init__(self) -> None:
                super().__init__()

                self.setMinimumSize(320, 240)
                self.setObjectName("priceWindow")
                self._setup_ui()

        def _setup_ui(self) -> None:
                self.setStyleSheet("background-color: black;")

                main_layout = QVBoxLayout()
                main_layout.setContentsMargins(16, 14, 16, 14)
                main_layout.setSpacing(10)
                self.setLayout(main_layout)

                top_bar = self._build_top_bar()
                main_layout.addLayout(top_bar)
                main_layout.addStretch()

                self.price_circle = self._build_price_circle()
                main_layout.addWidget(
                        self.price_circle,
                        alignment=Qt.AlignCenter,
                )
                main_layout.addStretch()

                info_row = self._build_info_row()
                main_layout.addLayout(info_row)
                main_layout.addStretch()

                bottom_row = self._build_bottom_row()
                main_layout.addLayout(bottom_row)

        def _build_top_bar(self) -> QHBoxLayout:
                layout = QHBoxLayout()
                layout.setContentsMargins(4, 0, 4, 0)
                layout.setSpacing(8)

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
                layout.addWidget(
                        self.battery_icon,
                        alignment=Qt.AlignLeft | Qt.AlignTop,
                )
                layout.addStretch()
                layout.addWidget(
                        self.settings_button,
                        alignment=Qt.AlignRight | Qt.AlignTop,
                )

                return layout

        def _build_price_circle(self) -> QFrame:
                circle = QFrame()
                circle.setObjectName("priceCircle")
                circle.setFixedSize(260, 210)
                circle.setStyleSheet(
                        """
                        QFrame#priceCircle {
                                background-color: #39d07a;
                                border-radius: 105px;
                        }
                        """
                )

                layout = QVBoxLayout()
                layout.setContentsMargins(14, 24, 14, 24)
                layout.setSpacing(0)
                circle.setLayout(layout)

                self.price_label = QLabel("0.062")
                self.price_label.setAlignment(Qt.AlignCenter)
                self.price_label.setStyleSheet(
                        "color: white; background: transparent;"
                )
                self.price_label.setFont(
                        QFont("Arial", 48, QFont.Bold)
                )

                self.unit_label = QLabel("€/kWh")
                self.unit_label.setAlignment(Qt.AlignCenter)
                self.unit_label.setStyleSheet(
                        "color: white; background: transparent;"
                )
                self.unit_label.setFont(QFont("Arial", 32))

                layout.addStretch()
                layout.addWidget(self.price_label)
                layout.addWidget(self.unit_label)
                layout.addStretch()

                return circle

        def _build_info_row(self) -> QHBoxLayout:
                layout = QHBoxLayout()
                layout.setContentsMargins(18, 0, 18, 0)
                layout.setSpacing(8)

                self.info_prefix_label = QLabel(
                        "Next Price Change:"
                )
                self.info_prefix_label.setStyleSheet(
                        "color: white; background: transparent;"
                )
                self.info_prefix_label.setFont(QFont("Arial", 26))

                self.info_value_label = QLabel("3 hours")
                self.info_value_label.setStyleSheet(
                        "color: #d14a4a; background: transparent;"
                )
                self.info_value_label.setFont(QFont("Arial", 26))

                layout.addStretch()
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
                        font-size: 18px;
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

                self.prev_button.setFixedHeight(32)
                self.next_button.setFixedHeight(32)

                layout.addWidget(
                        self.prev_button,
                        alignment=Qt.AlignLeft | Qt.AlignBottom,
                )
                layout.addStretch()
                layout.addWidget(
                        self.next_button,
                        alignment=Qt.AlignRight | Qt.AlignBottom,
                )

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

                color = color_map.get(
                        color_name.lower(),
                        "#39d07a",
                )

                self.price_circle.setStyleSheet(
                        f"""
                        QFrame#priceCircle {{
                                background-color: {color};
                                border-radius: 105px;
                        }}
                        """
                )

        def _set_upcoming_label(self, text: str) -> None:
                self.info_prefix_label.setText(text)
                self.info_value_label.setText("")