from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
        QWidget,
        QVBoxLayout,
        QHBoxLayout,
        QLabel,
        QPushButton,
        QFrame,
        QGridLayout,
        QLineEdit,
)

from views.components.top_bar import TopBar
from services.system_actions import SystemActions
from views.energy_profile_window import TouchDropdown


class EnergyProfileExtraWindow(QWidget):
        
        PEOPLE_OPTIONS = [
                "0",
                "1",
                "2",
                "3",
                "4",
                "5",
                "Custom",
        ]

        def __init__(self, system_actions: SystemActions) -> None:
                super().__init__()

                self.system_actions = system_actions

                self.setMinimumSize(320, 240)
                self.setObjectName("energyProfileExtraWindow")

                self._setup_ui()

        def _setup_ui(self) -> None:
                self.setStyleSheet("background-color: black;")

                main_layout = QVBoxLayout()
                main_layout.setContentsMargins(16, 14, 16, 14)
                main_layout.setSpacing(10)
                self.setLayout(main_layout)

                main_layout.addLayout(self._build_top_bar())

                title = QLabel("⚡ ENERGY PROFILE")
                title.setAlignment(Qt.AlignCenter)
                title.setStyleSheet(
                        "color: white; background: transparent;"
                )
                title.setFont(QFont("Arial", 24, QFont.Bold))

                main_layout.addWidget(title)

                main_layout.addSpacing(8)

                main_layout.addWidget(
                        self._create_profile_section(),
                        1,
                )

                bottom_layout = QHBoxLayout()
                bottom_layout.setContentsMargins(0, 0, 0, 0)

                self.prev_button = QPushButton("< PREV")

                self.prev_button.setCursor(Qt.PointingHandCursor)
                self.prev_button.setFixedHeight(32)

                self.prev_button.clicked.connect(self.close_all_dropdowns)

                self.prev_button.setStyleSheet(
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

                bottom_layout.addWidget(
                        self.prev_button,
                        alignment=Qt.AlignLeft | Qt.AlignBottom,
                )

                bottom_layout.addStretch()

                main_layout.addLayout(bottom_layout)

        def _build_top_bar(self) -> QHBoxLayout:
                self.top_bar_widget = TopBar(
                        show_settings_button=False
                )

                layout = QHBoxLayout()
                layout.setContentsMargins(0, 0, 0, 0)
                layout.setSpacing(0)

                layout.addWidget(self.top_bar_widget)

                return layout

        def _create_profile_section(self) -> QFrame:
                frame = QFrame()

                frame.setMinimumHeight(290)

                frame.setStyleSheet(
                        """
                        QFrame {
                                background-color: #111111;
                                border: 2px solid #cfcfcf;
                        }
                        """
                )

                layout = QVBoxLayout()
                layout.setContentsMargins(18, 14, 18, 14)
                layout.setSpacing(8)

                frame.setLayout(layout)

                grid = QGridLayout()
                grid.setContentsMargins(0, 0, 0, 0)
                grid.setHorizontalSpacing(18)
                grid.setVerticalSpacing(8)

                self.injection_cost_input = self._create_text_input(
                        "€/kWh"
                )
                self.injection_cost_input.setFixedWidth(352)
                
                container = self._create_form_container(
                        "PV Sell Price",
                        self.injection_cost_input,
                )

                self.people_22_05_dropdown, self.people_22_05_custom = (
                        self._create_people_input()
                )
                self.people_05_09_dropdown, self.people_05_09_custom = (
                        self._create_people_input()
                )
                self.people_09_13_dropdown, self.people_09_13_custom = (
                        self._create_people_input()
                )
                self.people_13_18_dropdown, self.people_13_18_custom = (
                        self._create_people_input()
                )
                self.people_18_22_dropdown, self.people_18_22_custom = (
                        self._create_people_input()
                )

                grid.addWidget(
                        container,
                        0,
                        0,
                        alignment=Qt.AlignTop,
                )

                grid.addWidget(
                        self._create_people_container(
                                "Number of people at home: 22h-05h",
                                self.people_22_05_dropdown,
                                self.people_22_05_custom,
                        ),
                        1,
                        0,
                        alignment=Qt.AlignTop,
                )

                grid.addWidget(
                        self._create_people_container(
                                "Number of people at home: 05h-09h",
                                self.people_05_09_dropdown,
                                self.people_05_09_custom,
                        ),
                        2,
                        0,
                        alignment=Qt.AlignTop,
                )

                grid.addWidget(
                        self._create_people_container(
                                "Number of people at home: 09h-13h",
                                self.people_09_13_dropdown,
                                self.people_09_13_custom,
                        ),
                        0,
                        1,
                        alignment=Qt.AlignTop,
                )

                grid.addWidget(
                        self._create_people_container(
                                "Number of people at home: 13h-18h",
                                self.people_13_18_dropdown,
                                self.people_13_18_custom,
                        ),
                        1,
                        1,
                        alignment=Qt.AlignTop,
                )

                grid.addWidget(
                        self._create_people_container(
                                "Number of people at home: 18h-22h",
                                self.people_18_22_dropdown,
                                self.people_18_22_custom,
                        ),
                        2,
                        1,
                        alignment=Qt.AlignTop,
                )

                grid.setColumnStretch(0, 1)
                grid.setColumnStretch(1, 1)

                layout.addLayout(grid)
                layout.addStretch()

                return frame

        def _create_form_container(
                self,
                label_text: str,
                widget: QWidget,
        ) -> QWidget:
                label = QLabel(label_text)

                label.setStyleSheet(
                        """
                        color: #cfcfcf;
                        background: transparent;
                        border: none;
                        """
                )

                label.setFont(QFont("Arial", 12, QFont.Bold))

                container = QWidget()

                container.setStyleSheet(
                        "background: transparent; border: none;"
                )

                layout = QVBoxLayout()

                layout.setContentsMargins(0, 0, 0, 0)
                layout.setSpacing(3)

                container.setLayout(layout)

                layout.addWidget(label)
                layout.addWidget(widget)

                return container

        def _create_people_input(self) -> tuple[TouchDropdown, QLineEdit]:
                dropdown = TouchDropdown(
                        self.PEOPLE_OPTIONS,
                        max_visible_items=4,
                )

                custom_input = self._create_text_input("Custom")
                custom_input.hide()

                dropdown.currentTextChanged.connect(
                        lambda text: custom_input.setVisible(text == "Custom")
                )

                return dropdown, custom_input


        def _create_people_container(
                self,
                label_text: str,
                dropdown: TouchDropdown,
                custom_input: QLineEdit,
        ) -> QWidget:
                label = QLabel(label_text)

                label.setStyleSheet(
                        """
                        color: #cfcfcf;
                        background: transparent;
                        border: none;
                        """
                )

                label.setFont(QFont("Arial", 11, QFont.Bold))

                container = QWidget()
                container.setStyleSheet("background: transparent; border: none;")

                layout = QVBoxLayout()
                layout.setContentsMargins(0, 0, 0, 0)
                layout.setSpacing(3)
                container.setLayout(layout)

                layout.addWidget(label)
                layout.addWidget(dropdown)
                layout.addWidget(custom_input)

                return container


        def _get_people_value(
                self,
                dropdown: TouchDropdown,
                custom_input: QLineEdit,
        ) -> str:
                value = dropdown.currentText()

                if value == "Custom":
                        return custom_input.text().strip()

                return value

        def _create_text_input(self, placeholder: str) -> QLineEdit:
                input_box = QLineEdit()

                input_box.setFixedHeight(30)
                input_box.setPlaceholderText(placeholder)

                original_focus_in = input_box.focusInEvent

                def custom_focus_in(event):
                        self.system_actions.open_keyboard()
                        original_focus_in(event)

                input_box.focusInEvent = custom_focus_in

                original_focus_out = input_box.focusOutEvent

                def custom_focus_out(event):
                        self.system_actions.close_keyboard()
                        original_focus_out(event)

                input_box.focusOutEvent = custom_focus_out

                input_box.setStyleSheet(
                        """
                        QLineEdit {
                                background-color: #cfcfcf;
                                color: #2b2b2b;
                                border: none;
                                padding-left: 8px;
                                font-size: 12px;
                                font-weight: 500;
                        }

                        QLineEdit:focus {
                                background-color: #d8d8d8;
                        }
                        """
                )

                return input_box

        def load_extra_payload(self, payload: dict) -> None:
                self.set_injection_cost(payload.get("injection_cost", ""))
                mapping = [
                          ("people_cycle_1", self.people_22_05_dropdown, self.people_22_05_custom),
                          ("people_cycle_2", self.people_05_09_dropdown, self.people_05_09_custom),
                          ("people_cycle_3", self.people_09_13_dropdown, self.people_09_13_custom),
                          ("people_cycle_4", self.people_13_18_dropdown, self.people_13_18_custom),
                          ("people_cycle_5", self.people_18_22_dropdown, self.people_18_22_custom),
                ]
                for key, dropdown, custom in mapping:
                        value = str(payload.get(key, "")).strip()
                        if value in self.PEOPLE_OPTIONS:
                                dropdown.setCurrentText(value)
                                custom.clear()
                                custom.hide()
                        elif value:
                                dropdown.setCurrentText("Custom")
                                custom.setText(value)
                                custom.show()


        def get_extra_payload(self) -> dict:
                return {
                        "injection_cost": (
                                self.injection_cost_input.text().strip() or "0"
                        ),
                        "people_cycle_1": self._get_people_value(
                                self.people_22_05_dropdown,
                                self.people_22_05_custom,
                        ),
                        "people_cycle_2": self._get_people_value(
                                self.people_05_09_dropdown,
                                self.people_05_09_custom,
                        ),
                        "people_cycle_3": self._get_people_value(
                                self.people_09_13_dropdown,
                                self.people_09_13_custom,
                        ),
                        "people_cycle_4": self._get_people_value(
                                self.people_13_18_dropdown,
                                self.people_13_18_custom,
                        ),
                        "people_cycle_5": self._get_people_value(
                                self.people_18_22_dropdown,
                                self.people_18_22_custom,
                        ),
                }

        def set_injection_cost(self, value: str) -> None:
                self.injection_cost_input.setText(str(value))

        def update_timestamp(self, timestamp: str) -> None:
                self.top_bar_widget.set_timestamp(timestamp)

        def close_all_dropdowns(self) -> None:
                dropdowns = [
                        self.people_22_05_dropdown,
                        self.people_05_09_dropdown,
                        self.people_09_13_dropdown,
                        self.people_13_18_dropdown,
                        self.people_18_22_dropdown,
                ]

                for dropdown in dropdowns:
                        dropdown.close_popup()

        def mousePressEvent(self, event) -> None:
                # Tapping outside the inputs drops focus, and the line edit's
                # focusOut handler hides the keyboard.
                focused_widget = self.focusWidget()
                if isinstance(focused_widget, QLineEdit):
                        focused_widget.clearFocus()
                super().mousePressEvent(event)

        def hideEvent(self, event) -> None:
                self.close_all_dropdowns()
                self.system_actions.close_keyboard()
                super().hideEvent(event)