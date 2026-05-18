from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
        QWidget,
        QVBoxLayout,
        QHBoxLayout,
        QLabel,
        QPushButton,
)

from views.components.top_bar import WifiIcon
from views.wifi_settings_window import WifiSettingsWindow
from services.system_actions import SystemActions


class WifiWindow(QWidget):
        def __init__(self, system_actions: SystemActions) -> None:
                super().__init__()

                self.system_actions = system_actions
                self.wifi_settings_window = None

                self.setMinimumSize(320, 240)
                self.setObjectName("wifiWindow")

                self._setup_ui()
                self.refresh_wifi_status()

        def _setup_ui(self) -> None:
                self.setStyleSheet("background-color: black;")

                main_layout = QVBoxLayout()
                main_layout.setContentsMargins(16, 14, 16, 14)
                main_layout.setSpacing(12)
                self.setLayout(main_layout)

                top_bar = self._build_top_bar()
                main_layout.addLayout(top_bar)

                main_layout.addSpacing(12)

                self.status_label = QLabel("")
                self.status_label.setAlignment(Qt.AlignCenter)
                self.status_label.setStyleSheet(
                        "color: white; background: transparent;"
                )
                self.status_label.setFont(QFont("Arial", 26, QFont.Bold))
                main_layout.addWidget(self.status_label)

                main_layout.addSpacing(4)

                self.ssid_label = QLabel("")
                self.ssid_label.setAlignment(Qt.AlignCenter)
                self.ssid_label.setStyleSheet(
                        "color: #cfcfcf; background: transparent;"
                )
                self.ssid_label.setFont(QFont("Arial", 18))
                self.ssid_label.setWordWrap(True)
                main_layout.addWidget(self.ssid_label)

                main_layout.addStretch()

                self.toggle_button = self._create_menu_button("")
                self.toggle_button.clicked.connect(self._toggle_wifi)
                main_layout.addWidget(
                        self.toggle_button,
                        alignment=Qt.AlignHCenter,
                )

                self.wifi_settings_button = self._create_menu_button(
                        "Open Wi-Fi Settings"
                )
                self.wifi_settings_button.clicked.connect(
                        self._open_wifi_settings
                )
                main_layout.addWidget(
                        self.wifi_settings_button,
                        alignment=Qt.AlignHCenter,
                )

                self.refresh_button = self._create_menu_button(
                        "Refresh Status"
                )
                self.refresh_button.clicked.connect(
                        self.refresh_wifi_status
                )
                main_layout.addWidget(
                        self.refresh_button,
                        alignment=Qt.AlignHCenter,
                )

                self.back_button = self._create_menu_button("Exit / Back")
                main_layout.addWidget(
                        self.back_button,
                        alignment=Qt.AlignHCenter,
                )

                main_layout.addStretch()

        def _build_top_bar(self) -> QHBoxLayout:
                layout = QHBoxLayout()
                layout.setContentsMargins(4, 0, 4, 0)
                layout.setSpacing(0)

                self.wifi_icon = WifiIcon()

                layout.addWidget(
                        self.wifi_icon,
                        alignment=Qt.AlignLeft | Qt.AlignTop,
                )
                layout.addStretch()

                return layout

        def _create_menu_button(self, text: str) -> QPushButton:
                button = QPushButton(text)
                button.setCursor(Qt.PointingHandCursor)
                button.setFixedSize(420, 52)
                button.setStyleSheet(
                        """
                        QPushButton {
                                background-color: #cfcfcf;
                                color: #2b2b2b;
                                border: none;
                                border-radius: 0px;
                                font-size: 18px;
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

        def _toggle_wifi(self) -> None:
                self.system_actions.toggle_wifi()
                self.refresh_wifi_status()

        def _open_wifi_settings(self) -> None:
                self.wifi_settings_window = WifiSettingsWindow()

                self.wifi_settings_window.setParent(self.window())
                self.wifi_settings_window.setWindowFlags(Qt.Window)

                self.wifi_settings_window.move(
                        (
                                self.window().width()
                                - self.wifi_settings_window.width()
                        )
                        // 2,
                        35,
                )

                self.wifi_settings_window.show()
                self.wifi_settings_window.raise_()

        def refresh_wifi_status(self) -> None:
                wifi_enabled = self.system_actions.is_wifi_enabled()
                current_ssid = self.system_actions.get_current_wifi_ssid()

                if wifi_enabled:
                        self.status_label.setText("Wi-Fi: ON")
                        self.toggle_button.setText("Turn Wi-Fi OFF")
                else:
                        self.status_label.setText("Wi-Fi: OFF")
                        self.toggle_button.setText("Turn Wi-Fi ON")

                if current_ssid:
                        self.ssid_label.setText(
                                f"Connected to: {current_ssid}"
                        )
                else:
                        self.ssid_label.setText("Not connected")

                self.wifi_icon.refresh_status()