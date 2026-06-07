from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QMessageBox
from PySide6.QtCore import QProcess
from PySide6.QtWidgets import (
        QWidget,
        QVBoxLayout,
        QHBoxLayout,
        QLabel,
        QPushButton,
)

from views.components.top_bar import TopBar
from services.system_actions import SystemActions
import subprocess, time


class SettingsWindow(QWidget):
        def __init__(self, system_actions: SystemActions) -> None:
                super().__init__()

                self.system_actions = system_actions

                self.setMinimumSize(320, 240)
                self.setObjectName("settingsWindow")

                self._setup_ui()

        def _setup_ui(self) -> None:
                self.setStyleSheet("background-color: black;")

                main_layout = QVBoxLayout()
                main_layout.setContentsMargins(16, 14, 16, 14)
                main_layout.setSpacing(12)
                self.setLayout(main_layout)

                top_bar = self._build_top_bar()
                main_layout.addLayout(top_bar)

                title = QLabel("⚙ SETTINGS")
                title.setAlignment(Qt.AlignCenter)
                title.setStyleSheet(
                        "color: white; background: transparent;"
                )
                title.setFont(QFont("Arial", 26, QFont.Bold))
                main_layout.addWidget(title)

                main_layout.addSpacing(10)

                self.energy_profile_button = self._create_menu_button(
                        "Energy Profile"
                )
                self.wifi_button = self._create_menu_button("Wi-Fi Setup")
                self.display_button = self._create_menu_button(
                        "Display && Brightness"
                )
                self.audio_button = self._create_menu_button("")
                self.back_button = self._create_menu_button("Exit / Back")

                self._update_audio_button_text()
                self.audio_button.clicked.connect(
                        self._update_sys
                )

                main_layout.addStretch()

                main_layout.addWidget(
                        self.energy_profile_button,
                        alignment=Qt.AlignHCenter,
                )
                main_layout.addWidget(
                        self.wifi_button,
                        alignment=Qt.AlignHCenter,
                )
                main_layout.addWidget(
                        self.display_button,
                        alignment=Qt.AlignHCenter,
                )
                main_layout.addWidget(
                        self.audio_button,
                        alignment=Qt.AlignHCenter,
                )
                main_layout.addWidget(
                        self.back_button,
                        alignment=Qt.AlignHCenter,
                )

                main_layout.addStretch()

        def _build_top_bar(self) -> QHBoxLayout:
                self.top_bar_widget = TopBar(
                        show_settings_button=False
                )

                layout = QHBoxLayout()
                layout.setContentsMargins(0, 0, 0, 0)
                layout.setSpacing(0)

                layout.addWidget(self.top_bar_widget)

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

        def show_popup(self, title: str, text: str) -> None:
                msg = QMessageBox(self)
                msg.setWindowTitle(title)
                msg.setText(text)
                msg.setIcon(QMessageBox.Information)
                msg.setStandardButtons(QMessageBox.Ok)
                msg.setModal(False)
                msg.show()
        def _update_sys(self) -> None:
                self.show_popup(
                        "System Update",
                        "Checking for updates...",
                )
                result = subprocess.run(
                        ["git", "pull"],
                        capture_output=True,
                        text=True,
                        check=False,
                )                
                if result.returncode != 0:
                        self.show_popup(
                                "System Update",
                                "Update failed.\nCheck network or repository.",
                        )
                        return

                is_updated = "atualizado" in result.stdout.strip().lower()
                if already_updated:
                        self.show_popup(
                                "System Update",
                                "System already up to date.",
                        )
                        return

                self.show_popup(
                        "System Update",
                        "Update installed.\nRebooting in 5 seconds...",
                )
                subprocess.run(
                        "git pull && sync && reboot",
                        shell=True,
                        check=False,
                )
                
        def _update_audio_button_text(self) -> None:
                self.audio_button.setText("Check for Updates and Reboot")

        def update_timestamp(self, timestamp: str) -> None:
                self.top_bar_widget.set_timestamp(timestamp)