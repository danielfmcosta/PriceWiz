from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
)

from views.price_window import WifiIcon, BatteryIcon


class SettingsWindow(QWidget):
    def __init__(self) -> None:
        super().__init__()

        self.setFixedSize(320, 240)
        self.setObjectName("settingsWindow")
        self._setup_ui()

    def _setup_ui(self) -> None:
        self.setStyleSheet("background-color: black;")

        main_layout = QVBoxLayout()
        main_layout.setContentsMargins(12, 6, 12, 10)
        main_layout.setSpacing(8)
        self.setLayout(main_layout)

        top_bar = self._build_top_bar()
        main_layout.addLayout(top_bar)

        title = QLabel("⚙ SETTINGS")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("color: white; background: transparent;")
        title.setFont(QFont("Arial", 18, QFont.Bold))
        main_layout.addWidget(title)

        main_layout.addSpacing(6)

        self.wifi_button = self._create_menu_button("Wi-Fi Setup")
        self.display_button = self._create_menu_button("Display && Brightness")
        self.audio_button = self._create_menu_button("Audio Alerts: ON")
        self.back_button = self._create_menu_button("Exit / Back")

        main_layout.addWidget(self.wifi_button, alignment=Qt.AlignHCenter)
        main_layout.addWidget(self.display_button, alignment=Qt.AlignHCenter)
        main_layout.addWidget(self.audio_button, alignment=Qt.AlignHCenter)
        main_layout.addWidget(self.back_button, alignment=Qt.AlignHCenter)

    def _build_top_bar(self) -> QHBoxLayout:
        layout = QHBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        self.wifi_icon = WifiIcon()
        self.battery_icon = BatteryIcon()

        layout.addWidget(self.wifi_icon, alignment=Qt.AlignLeft | Qt.AlignTop)
        layout.addWidget(self.battery_icon, alignment=Qt.AlignLeft | Qt.AlignTop)
        layout.addStretch()

        return layout

    def _create_menu_button(self, text: str) -> QPushButton:
        button = QPushButton(text)
        button.setCursor(Qt.PointingHandCursor)
        button.setFixedSize(280, 34)
        button.setStyleSheet(
            """
            QPushButton {
                background-color: #cfcfcf;
                color: #2b2b2b;
                border: none;
                border-radius: 0px;
                font-size: 12px;
                font-weight: 500;
                text-align: center;
            }
            QPushButton:hover {
                background-color: #cfcfcf;
            }
            QPushButton:pressed {
                background-color: #bdbdbd;
            }
            """
        )
        return button