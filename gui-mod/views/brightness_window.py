from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
        QWidget,
        QVBoxLayout,
        QHBoxLayout,
        QLabel,
        QPushButton,
        QSlider,
)

from views.components.top_bar import TopBar
from services.system_actions import SystemActions


class BrightnessWindow(QWidget):
        def __init__(self, system_actions: SystemActions) -> None:
                super().__init__()

                self.system_actions = system_actions

                self.setMinimumSize(320, 240)
                self.setObjectName("brightnessWindow")

                self._setup_ui()

        def _setup_ui(self) -> None:
                self.setStyleSheet("background-color: black;")

                main_layout = QVBoxLayout()
                main_layout.setContentsMargins(16, 14, 16, 14)
                main_layout.setSpacing(0)
                self.setLayout(main_layout)

                top_bar = self._build_top_bar()
                main_layout.addLayout(top_bar)

                main_layout.addStretch(2)

                title = QLabel("☀ BRIGHTNESS")
                title.setAlignment(Qt.AlignCenter)
                title.setStyleSheet(
                        "color: white; background: transparent;"
                )
                title.setFont(QFont("Arial", 24, QFont.Bold))
                main_layout.addWidget(title)

                main_layout.addSpacing(10)

                self.value_label = QLabel("")
                self.value_label.setAlignment(Qt.AlignCenter)
                self.value_label.setStyleSheet(
                        "color: white; background: transparent;"
                )
                self.value_label.setFont(
                        QFont("Arial", 34, QFont.Bold)
                )
                main_layout.addWidget(self.value_label)

                main_layout.addSpacing(18)

                slider_row = QHBoxLayout()
                slider_row.setContentsMargins(0, 0, 0, 0)
                slider_row.setSpacing(10)

                min_label = QLabel("0")
                min_label.setStyleSheet(
                        "color: white; background: transparent;"
                )
                min_label.setFont(QFont("Arial", 16))

                max_label = QLabel("100")
                max_label.setStyleSheet(
                        "color: white; background: transparent;"
                )
                max_label.setFont(QFont("Arial", 16))

                self.brightness_slider = QSlider(Qt.Horizontal)
                self.brightness_slider.setRange(0, 100)
                self.brightness_slider.setFixedWidth(420)
                self.brightness_slider.setValue(
                        self.system_actions.get_brightness()
                )
                self.brightness_slider.setStyleSheet(
                        """
                        QSlider::groove:horizontal {
                                border: none;
                                height: 7px;
                                background: #cfcfcf;
                                border-radius: 3px;
                        }

                        QSlider::sub-page:horizontal {
                                background: #cfcfcf;
                                border-radius: 3px;
                        }

                        QSlider::add-page:horizontal {
                                background: #5a5a5a;
                                border-radius: 3px;
                        }

                        QSlider::handle:horizontal {
                                background: #4da6ff;
                                border: 2px solid #1f4f7a;
                                width: 20px;
                                height: 20px;
                                margin: -7px 0;
                                border-radius: 10px;
                        }
                        """
                )
                self.brightness_slider.valueChanged.connect(
                        self._on_slider_changed
                )

                slider_row.addStretch()
                slider_row.addWidget(min_label)
                slider_row.addSpacing(6)
                slider_row.addWidget(self.brightness_slider)
                slider_row.addSpacing(6)
                slider_row.addWidget(max_label)
                slider_row.addStretch()

                main_layout.addLayout(slider_row)

                main_layout.addSpacing(30)

                self.back_button = self._create_menu_button(
                        "Exit / Back"
                )
                main_layout.addWidget(
                        self.back_button,
                        alignment=Qt.AlignHCenter,
                )

                main_layout.addSpacing(12)

                self.shutdown_button = self._create_shutdown_button(
                        "⏻ Shut Down"
                )
                main_layout.addWidget(
                        self.shutdown_button,
                        alignment=Qt.AlignHCenter,
                )

                main_layout.addStretch(3)

                self._update_brightness_label()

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
                button.setFixedSize(420, 48)
                button.setStyleSheet(
                        """
                        QPushButton {
                                background-color: #cfcfcf;
                                color: #2b2b2b;
                                border: none;
                                border-radius: 0px;
                                font-size: 16px;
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

        def _create_shutdown_button(self, text: str) -> QPushButton:
                button = QPushButton(text)
                button.setCursor(Qt.PointingHandCursor)
                button.setFixedSize(420, 48)
                button.setStyleSheet(
                        """
                        QPushButton {
                                background-color: #b03030;
                                color: white;
                                border: none;
                                border-radius: 0px;
                                font-size: 16px;
                                font-weight: 500;
                                text-align: center;
                        }
                        QPushButton:hover {
                                background-color: #b03030;
                        }
                        QPushButton:pressed {
                                background-color: #8a2424;
                        }
                        """
                )
                return button

        def _on_slider_changed(self, value: int) -> None:
                self.system_actions.set_brightness(value)
                self._update_brightness_label(value)

        def _update_brightness_label(
                self,
                value: int | None = None,
        ) -> None:
                if value is None:
                        value = self.system_actions.get_brightness()

                self.value_label.setText(f"{value}%")

        def update_timestamp(self, timestamp: str) -> None:
                self.top_bar_widget.set_timestamp(timestamp)