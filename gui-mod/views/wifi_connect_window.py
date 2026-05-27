from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
        QWidget,
        QVBoxLayout,
        QHBoxLayout,
        QLabel,
        QPushButton,
        QLineEdit,
)

from views.components.top_bar import TopBar
from services.system_actions import SystemActions


class WifiConnectWindow(QWidget):
        def __init__(self, system_actions: SystemActions) -> None:
                super().__init__()

                self.system_actions = system_actions

                self.setMinimumSize(800, 480)
                self.setObjectName("wifiConnectWindow")

                self._setup_ui()

        def _setup_ui(self) -> None:
                self.setStyleSheet("background-color: black;")

                main_layout = QVBoxLayout()
                main_layout.setContentsMargins(24, 14, 24, 14)
                main_layout.setSpacing(14)

                self.setLayout(main_layout)

                top_bar = self._build_top_bar()
                main_layout.addLayout(top_bar)

                title = QLabel("Wi-Fi Setup")
                title.setAlignment(Qt.AlignCenter)
                title.setStyleSheet(
                        "color: white; background: transparent;"
                )
                title.setFont(QFont("Arial", 26, QFont.Bold))

                main_layout.addWidget(title)

                main_layout.addSpacing(10)

                self.ssid_input = QLineEdit()
                self.ssid_input.setPlaceholderText("Wi-Fi name")

                self.password_input = QLineEdit()
                self.password_input.setPlaceholderText("Password")
                self.password_input.setEchoMode(
                        QLineEdit.Password
                )

                self._style_input(self.ssid_input)
                self._style_input(self.password_input)

                main_layout.addWidget(self.ssid_input)
                main_layout.addWidget(self.password_input)

                self.status_label = QLabel("")
                self.status_label.setAlignment(Qt.AlignCenter)
                self.status_label.setStyleSheet(
                        "color: #cfcfcf;"
                )
                self.status_label.setFont(QFont("Arial", 16))

                main_layout.addWidget(self.status_label)

                main_layout.addStretch()

                self.connect_button = QPushButton("Connect")
                self.back_button = QPushButton("Exit / Back")

                self._style_button(self.connect_button)
                self._style_button(self.back_button)

                main_layout.addWidget(
                        self.connect_button,
                        alignment=Qt.AlignHCenter,
                )

                main_layout.addWidget(
                        self.back_button,
                        alignment=Qt.AlignHCenter,
                )

                main_layout.addStretch()

                self.connect_button.clicked.connect(
                        self._handle_connect
                )

                self.ssid_input.installEventFilter(self)
                self.password_input.installEventFilter(self)

        def _build_top_bar(self) -> QHBoxLayout:
                self.top_bar_widget = TopBar(
                        show_settings_button=False
                )

                layout = QHBoxLayout()
                layout.setContentsMargins(0, 0, 0, 0)

                layout.addWidget(self.top_bar_widget)

                return layout

        def _style_input(self, widget: QLineEdit) -> None:
                widget.setFixedHeight(54)

                widget.setStyleSheet(
                        """
                        QLineEdit {
                                background-color: #d9d9d9;
                                color: black;
                                border: none;
                                padding-left: 14px;
                                font-size: 20px;
                        }
                        """
                )

        def _style_button(self, button: QPushButton) -> None:
                button.setFixedSize(420, 52)

                button.setStyleSheet(
                        """
                        QPushButton {
                                background-color: #cfcfcf;
                                color: #2b2b2b;
                                border: none;
                                font-size: 18px;
                        }
                        """
                )

        def eventFilter(self, obj, event) -> bool:
                if obj in (
                        self.ssid_input,
                        self.password_input,
                ):
                        if event.type() == event.Type.FocusIn:
                                self._open_keyboard()

                return super().eventFilter(obj, event)
        
        def _open_keyboard(self) -> None:
                print("OPEN KEYBOARD CALLED")
                self.system_actions.open_keyboard()

        def _handle_connect(self) -> None:
                ssid = self.ssid_input.text().strip()
                password = self.password_input.text().strip()

                if not ssid:
                        self.status_label.setText(
                                "Insert Wi-Fi name"
                        )
                        return

                success, message = (
                        self.system_actions.connect_to_wifi(
                                ssid,
                                password,
                        )
                )

                self.status_label.setText(message)
        
        def mousePressEvent(self, event) -> None:
                clicked_widget = self.childAt(event.position().toPoint())

                if clicked_widget not in (
                        self.ssid_input,
                        self.password_input,
                ):
                        focused_widget = self.focusWidget()

                        if focused_widget in (
                                self.ssid_input,
                                self.password_input,
                        ):
                                focused_widget.clearFocus()

                        self.system_actions.close_keyboard()

                super().mousePressEvent(event)

        def update_timestamp(self, timestamp: str) -> None:
                self.top_bar_widget.set_timestamp(timestamp)