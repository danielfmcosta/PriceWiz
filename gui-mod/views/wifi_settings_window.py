import subprocess

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
        QWidget,
        QVBoxLayout,
        QHBoxLayout,
        QLabel,
        QPushButton,
        QListWidget,
        QListWidgetItem,
        QLineEdit,
)

class WifiSettingsWindow(QWidget):
        def __init__(self) -> None:
                super().__init__()

                self.selected_ssid = ""

                self.setWindowTitle("Wi-Fi Settings")
                self.setFixedSize(520, 420)
                self.setWindowModality(Qt.ApplicationModal)
                self.setStyleSheet("background-color: black;")

                self._setup_ui()
                self.refresh_networks()

        def _setup_ui(self) -> None:
                layout = QVBoxLayout()
                layout.setContentsMargins(18, 18, 18, 18)
                layout.setSpacing(12)
                self.setLayout(layout)

                title = QLabel("Select Wi-Fi Network")
                title.setAlignment(Qt.AlignCenter)
                title.setStyleSheet("color: white; background: transparent;")
                title.setFont(QFont("Arial", 22, QFont.Bold))
                layout.addWidget(title)

                self.network_list = QListWidget()
                self.network_list.setStyleSheet(
                        """
                        QListWidget {
                                background-color: #cfcfcf;
                                color: #2b2b2b;
                                border: none;
                                font-size: 16px;
                        }
                        QListWidget::item {
                                height: 38px;
                                padding-left: 10px;
                        }
                        QListWidget::item:selected {
                                background-color: #9f9f9f;
                                color: black;
                        }
                        """
                )
                self.network_list.itemClicked.connect(self._on_network_selected)
                layout.addWidget(self.network_list)

                self.password_input = QLineEdit()
                self.password_input.setPlaceholderText("Wi-Fi password")
                self.password_input.setEchoMode(QLineEdit.Password)
                self.password_input.setFixedHeight(42)
                self.password_input.setStyleSheet(
                        """
                        QLineEdit {
                                background-color: #cfcfcf;
                                color: #2b2b2b;
                                border: none;
                                padding-left: 10px;
                                font-size: 16px;
                        }
                        """
                )
                self.password_input.hide()

                self.password_input.focusInEvent = self._password_focus_in
                self.password_input.focusOutEvent = self._password_focus_out

                layout.addWidget(self.password_input)

                self.status_label = QLabel("")
                self.status_label.setAlignment(Qt.AlignCenter)
                self.status_label.setStyleSheet(
                        "color: #cfcfcf; background: transparent;"
                )
                self.status_label.setFont(QFont("Arial", 14))
                layout.addWidget(self.status_label)

                button_row = QHBoxLayout()
                button_row.setSpacing(12)

                self.connect_button = self._create_button("Connect")
                self.close_button = self._create_button("Close")

                self.connect_button.clicked.connect(self.connect_to_network)
                self.close_button.clicked.connect(self.close)

                button_row.addWidget(self.connect_button)
                button_row.addWidget(self.close_button)

                layout.addLayout(button_row)

        def _create_button(self, text: str) -> QPushButton:
                button = QPushButton(text)
                button.setCursor(Qt.PointingHandCursor)
                button.setFixedHeight(46)
                button.setStyleSheet(
                        """
                        QPushButton {
                                background-color: #cfcfcf;
                                color: #2b2b2b;
                                border: none;
                                font-size: 16px;
                                font-weight: 500;
                        }
                        QPushButton:pressed {
                                background-color: #bdbdbd;
                        }
                        """
                )
                return button

        def refresh_networks(self) -> None:
                self.network_list.clear()
                self.status_label.setText("Scanning networks...")

                try:
                        subprocess.run(
                                ["nmcli", "dev", "wifi", "rescan"],
                                capture_output=True,
                                text=True,
                                check=False,
                        )

                        result = subprocess.run(
                                [
                                        "nmcli",
                                        "-t",
                                        "-f",
                                        "ssid,signal,security",
                                        "dev",
                                        "wifi",
                                        "list",
                                ],
                                capture_output=True,
                                text=True,
                                check=False,
                        )

                        seen_ssids = set()

                        for line in result.stdout.splitlines():
                                parts = line.split(":")
                                if len(parts) < 3:
                                        continue

                                ssid = parts[0].strip()
                                signal = parts[1].strip()
                                security = parts[2].strip()

                                if not ssid or ssid in seen_ssids:
                                        continue

                                seen_ssids.add(ssid)

                                security_text = (
                                        "Open" if not security else "Secured"
                                )
                                item_text = (
                                        f"{ssid}   ({signal}%)   "
                                        f"{security_text}"
                                )

                                item = QListWidgetItem(item_text)
                                item.setData(Qt.UserRole, ssid)
                                self.network_list.addItem(item)

                        self.status_label.setText("Select a network")

                except Exception as exc:
                        self.status_label.setText(f"Scan error: {exc}")

        def _on_network_selected(self, item: QListWidgetItem) -> None:
                self.selected_ssid = item.data(Qt.UserRole)

                self.network_list.hide()
                self.password_input.show()
                self.password_input.setFocus()

                self.status_label.setText(f"Selected: {self.selected_ssid}")

        def connect_to_network(self) -> None:
                if not self.selected_ssid:
                        self.status_label.setText("Select a network first")
                        return

                password = self.password_input.text().strip()
                self.status_label.setText("Connecting...")

                command = [
                        "nmcli",
                        "dev",
                        "wifi",
                        "connect",
                        self.selected_ssid,
                ]

                if password:
                        command.extend(["password", password])

                try:
                        result = subprocess.run(
                                command,
                                capture_output=True,
                                text=True,
                                check=False,
                        )

                        if result.returncode == 0:
                                self.status_label.setText(
                                        f"Connected to {self.selected_ssid}"
                                )
                                self.close_virtual_keyboard()
                        else:
                                error_text = result.stderr.strip()
                                self.status_label.setText(
                                        error_text or "Connection failed"
                                )

                except Exception as exc:
                        self.status_label.setText(f"Connection error: {exc}")

        def open_virtual_keyboard(self) -> None:
                try:
                        subprocess.Popen(["squeekboard"])
                except FileNotFoundError:
                        pass

        def close_virtual_keyboard(self) -> None:
                subprocess.run(
                        ["pkill", "-f", "squeekboard"],
                        capture_output=True,
                        text=True,
                        check=False,
                )

        def _password_focus_in(self, event) -> None:
                self.open_virtual_keyboard()
                QLineEdit.focusInEvent(self.password_input, event)

        def _password_focus_out(self, event) -> None:
                self.close_virtual_keyboard()
                QLineEdit.focusOutEvent(self.password_input, event)

        def mousePressEvent(self, event) -> None:
                if self.password_input.hasFocus():
                        self.password_input.clearFocus()
                super().mousePressEvent(event)

        def closeEvent(self, event) -> None:
                self.close_virtual_keyboard()
                super().closeEvent(event)