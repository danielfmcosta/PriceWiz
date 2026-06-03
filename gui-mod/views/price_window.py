from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QPixmap
from PySide6.QtWidgets import (
        QFrame,
        QHBoxLayout,
        QLabel,
        QPushButton,
        QVBoxLayout,
        QWidget,
)

from views.components.top_bar import TopBar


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

                self._build_indicators_overlay()

                self.price_circle = self._build_price_circle()
                self.price_circle.setParent(self)
                self.price_circle.show()

                main_layout.addStretch()

                main_layout.addStretch()

                self._build_price_move_overlay()
                self._build_eod_overlay()

                bottom_row = self._build_bottom_row()
                main_layout.addLayout(bottom_row)

        def _build_top_bar(self) -> QHBoxLayout:
                self.top_bar_widget = TopBar()

                self.settings_button = self.top_bar_widget.settings_button

                layout = QHBoxLayout()
                layout.setContentsMargins(0, 0, 0, 0)
                layout.setSpacing(0)

                layout.addWidget(self.top_bar_widget)

                return layout

        def _build_indicators_overlay(self) -> None:
                self.weather_widget = QWidget(self)
                self.weather_widget.setStyleSheet("background: transparent;")
                self.weather_widget.setGeometry(32, 82, 150, 110)

                self.weather_icon_label = QLabel()
                self.weather_icon_label.setFixedSize(60, 60)
                self.weather_icon_label.setStyleSheet("background: transparent;")
                self.weather_icon_label.setScaledContents(True)

                self.weather_current_label = QLabel("--°C")
                self.weather_current_label.setStyleSheet(
                        "color: white; background: transparent;"
                )
                self.weather_current_label.setFont(
                        QFont("Arial", 18, QFont.Bold)
                )
                self.weather_current_label.setAlignment(Qt.AlignCenter)

                left_weather_layout = QVBoxLayout()
                left_weather_layout.setContentsMargins(0, 0, 0, 0)
                left_weather_layout.setSpacing(4)
                left_weather_layout.addWidget(
                        self.weather_icon_label,
                        alignment=Qt.AlignCenter,
                )
                left_weather_layout.addWidget(
                        self.weather_current_label,
                        alignment=Qt.AlignCenter,
                )

                left_weather_widget = QWidget()
                left_weather_widget.setStyleSheet("background: transparent;")
                left_weather_widget.setLayout(left_weather_layout)

                self.weather_limits_label = QLabel("--°C\n--°C")
                self.weather_limits_label.setStyleSheet(
                        "color: white; background: transparent;"
                )
                self.weather_limits_label.setFont(
                        QFont("Arial", 16, QFont.Bold)
                )
                self.weather_limits_label.setAlignment(Qt.AlignLeft | Qt.AlignTop)
                self.weather_limits_label.setContentsMargins(0, 6, 0, 0)

                weather_layout = QHBoxLayout()
                weather_layout.setContentsMargins(0, 0, 0, 0)
                weather_layout.setSpacing(12)
                weather_layout.addWidget(left_weather_widget)
                weather_layout.addWidget(self.weather_limits_label)
                self.weather_widget.setLayout(weather_layout)

                self.co2_widget = QWidget(self)
                self.co2_widget.setStyleSheet("background: transparent;")
                self.co2_widget.setGeometry(570, 68, 210, 130)

                self.co2_title_label = QLabel("CO2 INDEX: --")
                self.co2_title_label.setStyleSheet(
                        "color: white; background: transparent;"
                )
                self.co2_title_label.setFont(
                        QFont("Arial", 16, QFont.Bold)
                )
                self.co2_title_label.setAlignment(Qt.AlignCenter)

                self.co2_icon_label = QLabel()
                self.co2_icon_label.setFixedSize(82, 82)
                self.co2_icon_label.setStyleSheet("background: transparent;")
                self.co2_icon_label.setScaledContents(True)

                co2_layout = QVBoxLayout()
                co2_layout.setContentsMargins(0, 0, 0, 0)
                co2_layout.setSpacing(2)
                co2_layout.addWidget(
                        self.co2_title_label,
                        alignment=Qt.AlignCenter,
                )
                co2_layout.addWidget(
                        self.co2_icon_label,
                        alignment=Qt.AlignCenter,
                )

                self.co2_widget.setLayout(co2_layout)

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

        def _build_price_move_overlay(self) -> None:
                self.info_prefix_label = QLabel(self)
                self.info_prefix_label.setStyleSheet(
                        "color: white; background: transparent;"
                )
                self.info_prefix_label.setFont(QFont("Arial", 16, QFont.Bold))
                self.info_prefix_label.setAlignment(
                        Qt.AlignCenter
                )
                self.info_prefix_label.setWordWrap(True)
                self.info_prefix_label.setText("Next price move")
        
        def _build_eod_overlay(self) -> None:
                self.eod_label = QLabel(self)

                self.eod_label.setStyleSheet(
                        "color: white; background: transparent;"
                )

                self.eod_label.setFont(
                        QFont("Arial", 16, QFont.Bold)
                )

                self.eod_label.setAlignment(
                        Qt.AlignCenter
                )

                self.eod_label.setWordWrap(True)

                self.eod_label.setText(
                        "Estimated\nEOD Cost:\n0.00€"
                )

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

        def update_weather(
                self,
                curr: int,
                high: int,
                low: int,
                icon_path: str,
        ) -> None:
                self.weather_current_label.setText(
                        f"{curr}°C"
                )

                self.weather_limits_label.setText(
                        f"{high}°C\n{low}°C"
                )

                pixmap = QPixmap(icon_path)

                if not pixmap.isNull():
                        self.weather_icon_label.setPixmap(
                                pixmap.scaled(
                                        60,
                                        60,
                                        Qt.KeepAspectRatio,
                                        Qt.SmoothTransformation,
                                )
                        )
                else:
                        self.weather_icon_label.clear()

        def update_co2(
                self,
                index: int,
                icon_path: str,
        ) -> None:
                self.co2_title_label.setText(
                        f"CO2 INDEX: {index}"
                )

                pixmap = QPixmap(icon_path)

                if not pixmap.isNull():
                        self.co2_icon_label.setPixmap(
                                pixmap.scaled(
                                        82,
                                        82,
                                        Qt.KeepAspectRatio,
                                        Qt.SmoothTransformation,
                                )
                        )
                else:
                        self.co2_icon_label.clear()

        def _set_circle_color(self, color_name: str) -> None:
                color_map = {
                        "green": "#00d96f",
                        "yellow": "#f1c40f",
                        "red": "#ff4d4d",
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
                formatted = text

                if " at " in text:
                        first, second = text.split(" at ", 1)
                        formatted = f"{first}\nat {second}"

                self.info_prefix_label.setText(formatted)

        def update_eod_cost(
                self,
                value: float,
        ) -> None:
                self.eod_label.setText(
                        f"Estimated\nEOD Cost:\n{value:.2f}€"
                )

        def update_timestamp(self, timestamp: str) -> None:
                self.top_bar_widget.set_timestamp(timestamp)
        
        def resizeEvent(self, event) -> None:
                super().resizeEvent(event)

                if hasattr(self, "price_circle"):
                        circle_width = self.price_circle.width()
                        circle_height = self.price_circle.height()

                        self.price_circle.move(
                                (self.width() - circle_width) // 2,
                                (self.height() - circle_height) // 2,
                        )

                if hasattr(self, "weather_widget"):
                        self.weather_widget.setGeometry(
                                32,
                                82,
                                150,
                                110,
                        )

                if hasattr(self, "co2_widget"):
                        self.co2_widget.setGeometry(
                                self.width() - 240,
                                68,
                                210,
                                130,
                        )
                
                if hasattr(self, "info_prefix_label"):
                        self.info_prefix_label.setGeometry(
                                self.width() - 290,
                                self.height() - 165,
                                310,
                                100,
                        )
                
                if hasattr(self, "eod_label"):
                        self.eod_label.setGeometry(
                                10,
                                self.height() - 160,
                                220,
                                100,
                        )