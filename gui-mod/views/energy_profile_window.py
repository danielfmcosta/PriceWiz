from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
import subprocess
from PySide6.QtWidgets import (
        QWidget,
        QVBoxLayout,
        QHBoxLayout,
        QGridLayout,
        QLabel,
        QPushButton,
        QFrame,
        QListWidget,
        QListWidgetItem,
        QScroller,
        QLineEdit,
)

from views.components.top_bar import TopBar
from services.system_actions import SystemActions


class TouchDropdown(QWidget):
        currentTextChanged = Signal(str)

        ITEM_HEIGHT = 30
        MIN_POPUP_HEIGHT = 60

        def __init__(
                self,
                items: list[str],
                max_visible_items: int = 4,
        ) -> None:
                super().__init__()

                self.items = items
                self.max_visible_items = max_visible_items
                self.current_index = 0

                self.button = QPushButton(items[0] if items else "")
                self.button.setCursor(Qt.PointingHandCursor)
                self.button.setFixedHeight(30)
                self.button.clicked.connect(self._toggle_popup)

                layout = QVBoxLayout()
                layout.setContentsMargins(0, 0, 0, 0)
                layout.addWidget(self.button)
                self.setLayout(layout)

                self.popup = QFrame()
                self.popup.setWindowFlags(Qt.Popup | Qt.FramelessWindowHint)
                self.popup.hide()

                popup_layout = QVBoxLayout()
                popup_layout.setContentsMargins(0, 0, 0, 0)
                popup_layout.setSpacing(0)
                self.popup.setLayout(popup_layout)

                self.list_widget = QListWidget()
                self.list_widget.setVerticalScrollBarPolicy(
                        Qt.ScrollBarAlwaysOff
                )
                self.list_widget.setHorizontalScrollBarPolicy(
                        Qt.ScrollBarAlwaysOff
                )

                QScroller.grabGesture(
                        self.list_widget.viewport(),
                        QScroller.TouchGesture,
                )
                QScroller.grabGesture(
                        self.list_widget.viewport(),
                        QScroller.LeftMouseButtonGesture,
                )

                for item_text in items:
                        self.list_widget.addItem(QListWidgetItem(item_text))

                self.list_widget.itemClicked.connect(self._select_item)
                self.list_widget.itemPressed.connect(self._select_item)

                popup_layout.addWidget(self.list_widget)
                self._apply_style()

        def _apply_style(self) -> None:
                self.button.setStyleSheet(
                        """
                        QPushButton {
                                background-color: #cfcfcf;
                                color: #2b2b2b;
                                border: none;
                                padding-left: 8px;
                                text-align: left;
                                font-size: 12px;
                                font-weight: 500;
                        }
                        QPushButton:pressed {
                                background-color: #bdbdbd;
                        }
                        """
                )

                self.popup.setStyleSheet(
                        """
                        QFrame {
                                background-color: #cfcfcf;
                                border: 1px solid #9a9a9a;
                        }
                        QListWidget {
                                background-color: #cfcfcf;
                                color: #2b2b2b;
                                border: none;
                                font-size: 12px;
                        }
                        QListWidget::item {
                                height: 30px;
                                padding-left: 8px;
                        }
                        QListWidget::item:selected {
                                background-color: #bdbdbd;
                                color: #2b2b2b;
                        }
                        """
                )

        def _toggle_popup(self) -> None:
                if self.popup.isVisible():
                        self.popup.hide()
                else:
                        self._show_popup()

        def _show_popup(self) -> None:
                visible_items = min(len(self.items), self.max_visible_items)
                desired_height = visible_items * self.ITEM_HEIGHT

                main_window = self.window()
                global_pos = self.mapToGlobal(self.rect().bottomLeft())
                local_pos = main_window.mapFromGlobal(global_pos)

                x = local_pos.x()
                y = local_pos.y()

                available_height_below = main_window.height() - y - 4
                popup_height = min(desired_height, available_height_below)

                if popup_height < self.MIN_POPUP_HEIGHT:
                        popup_height = self.MIN_POPUP_HEIGHT

                self.popup.setParent(main_window)
                self.popup.setGeometry(x, y, self.width(), popup_height)
                self.popup.show()
                self.popup.raise_()

        def _select_item(self, item: QListWidgetItem) -> None:
                self.current_index = self.list_widget.row(item)
                self.button.setText(item.text())
                self.popup.hide()
                self.currentTextChanged.emit(item.text())

        def currentText(self) -> str:
                return self.button.text()

        def setCurrentText(self, text: str) -> None:
                if text in self.items:
                        self.current_index = self.items.index(text)
                        self.button.setText(text)
                        self.list_widget.setCurrentRow(self.current_index)
                        self.currentTextChanged.emit(text)

        def close_popup(self) -> None:
                self.popup.hide()


class EnergyProfileWindow(QWidget):
        CONTRACTED_POWER_OPTIONS = [
                "1.15 kVA",
                "2.30 kVA",
                "3.45 kVA",
                "4.60 kVA",
                "5.75 kVA",
                "6.90 kVA",
                "10.35 kVA",
                "13.80 kVA",
                "17.25 kVA",
                "20.70 kVA",
                "27.60 kVA",
                "34.50 kVA",
                "41.40 kVA",
        ]

        ENERGY_SUPPLIERS = [
                "Alfa Energia",
                "Coopérnico",
                "EDP Comercial",
                "Endesa",
                "Galp",
                "Goldenergy",
                "Iberdrola",
                "MEO Energia",
                "Repsol",
                "SU Eletricidade",
        ]

        TARIFF_TYPE_OPTIONS = ["Fixed", "Indexed"]

        TARIFF_PERIOD_OPTIONS = [
                "Simple",
                "Bi-hourly (daily cycle)",
                "Bi-hourly (weekly cycle)",
                "Tri-hourly (daily cycle)",
                "Tri-hourly (weekly cycle)",
        ]

        PV_CAPACITY_OPTIONS = [
                "500 W",
                "1000 W",
                "1500 W",
                "2000 W",
                "3000 W",
                "4000 W",
                "5000 W",
                "6000 W",
                "Custom",
        ]

        def __init__(self, system_actions: SystemActions) -> None:
                super().__init__()

                self.system_actions = system_actions
                self.keyboard_process = None

                self.setMinimumSize(320, 240)
                self.setObjectName("energyProfileWindow")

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
                title.setStyleSheet("color: white; background: transparent;")
                title.setFont(QFont("Arial", 24, QFont.Bold))
                main_layout.addWidget(title)

                main_layout.addSpacing(8)
                main_layout.addWidget(self._create_profile_section(), 1)

                buttons_layout = QHBoxLayout()
                buttons_layout.setSpacing(18)

                self.submit_button = self._create_menu_button("Save")
                self.back_button = self._create_menu_button("< PREV")
                self.next_button = self._create_menu_button("LOAD SHAPING >")

                self.submit_button.clicked.connect(self.close_all_dropdowns)
                self.back_button.clicked.connect(self.close_all_dropdowns)
                self.next_button.clicked.connect(self.close_all_dropdowns)

                buttons_layout.addWidget(
                        self.back_button,
                        alignment=Qt.AlignLeft,
                )

                buttons_layout.addStretch()
                buttons_layout.addWidget(self.submit_button)
                buttons_layout.addStretch()
                buttons_layout.addWidget(
                        self.next_button,
                        alignment=Qt.AlignRight,
                )

                main_layout.addLayout(buttons_layout)
                self._update_price_fields_visibility()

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
                frame = self._create_base_section_frame()
                frame.setMinimumHeight(290)

                layout = QVBoxLayout()
                layout.setContentsMargins(18, 14, 18, 14)
                layout.setSpacing(8)
                frame.setLayout(layout)

                self.main_grid = QGridLayout()
                self.main_grid.setContentsMargins(0, 0, 0, 0)
                self.main_grid.setHorizontalSpacing(18)
                self.main_grid.setVerticalSpacing(8)

                self.tariff_type_dropdown = self._create_dropdown(
                        self.TARIFF_TYPE_OPTIONS,
                        max_visible=2,
                )
                self.tariff_period_dropdown = self._create_dropdown(
                        self.TARIFF_PERIOD_OPTIONS,
                        max_visible=4,
                )
                self.energy_supplier_dropdown = self._create_dropdown(
                        sorted(self.ENERGY_SUPPLIERS),
                        max_visible=4,
                )
                self.contracted_power_dropdown = self._create_dropdown(
                        self.CONTRACTED_POWER_OPTIONS,
                        max_visible=4,
                )

                self.pv_capacity_dropdown = self._create_dropdown(
                        self.PV_CAPACITY_OPTIONS,
                        max_visible=4,
                )
                self.pv_capacity_custom_input = self._create_text_input(
                        "Custom capacity (W)"
                )
                self.pv_capacity_custom_input.hide()

                self.postal_code_input = self._create_text_input(
                        "Postal code"
                )

                self.price1_label, self.price1_input = self._create_form_item(
                        "Energy price",
                        self._create_text_input("€/kWh"),
                )
                self.price2_label, self.price2_input = self._create_form_item(
                        "Off-peak price",
                        self._create_text_input("€/kWh"),
                )
                self.price3_label, self.price3_input = self._create_form_item(
                        "Peak price",
                        self._create_text_input("€/kWh"),
                )

                self.price1_container = self._create_existing_form_container(
                        self.price1_label,
                        self.price1_input,
                )
                self.price2_container = self._create_existing_form_container(
                        self.price2_label,
                        self.price2_input,
                )
                self.price3_container = self._create_existing_form_container(
                        self.price3_label,
                        self.price3_input,
                )

                self.tri_prices_row = QWidget()
                self.tri_prices_row.setStyleSheet(
                        "background: transparent; border: none;"
                )

                self.tri_prices_layout = QGridLayout()
                self.tri_prices_layout.setContentsMargins(0, 0, 0, 0)
                self.tri_prices_layout.setHorizontalSpacing(18)
                self.tri_prices_layout.setVerticalSpacing(0)
                self.tri_prices_row.setLayout(self.tri_prices_layout)
                self.tri_prices_row.hide()

                self._add_grid_form_item(
                        self.main_grid,
                        0,
                        0,
                        "Tariff type",
                        self.tariff_type_dropdown,
                )
                self._add_grid_form_item(
                        self.main_grid,
                        0,
                        1,
                        "Tariff period",
                        self.tariff_period_dropdown,
                )

                self._add_grid_form_item(
                        self.main_grid,
                        1,
                        0,
                        "Supplier",
                        self.energy_supplier_dropdown,
                )
                self._add_grid_form_item(
                        self.main_grid,
                        1,
                        1,
                        "Contracted power",
                        self.contracted_power_dropdown,
                )

                self.main_grid.addWidget(
                        self.tri_prices_row,
                        2,
                        0,
                        1,
                        2,
                        alignment=Qt.AlignTop,
                )

                self.pv_capacity_container = self._create_pv_capacity_container()
                self.main_grid.addWidget(
                        self.pv_capacity_container,
                        3,
                        0,
                        alignment=Qt.AlignTop,
                )

                self._add_grid_form_item(
                        self.main_grid,
                        3,
                        1,
                        "Postal code",
                        self.postal_code_input,
                )

                self.main_grid.setColumnStretch(0, 1)
                self.main_grid.setColumnStretch(1, 1)

                layout.addLayout(self.main_grid)
                layout.addStretch()

                self.tariff_type_dropdown.currentTextChanged.connect(
                        lambda _: self._update_price_fields_visibility()
                )
                self.tariff_period_dropdown.currentTextChanged.connect(
                        lambda _: self._update_price_fields_visibility()
                )
                self.pv_capacity_dropdown.currentTextChanged.connect(
                        lambda text: self.pv_capacity_custom_input.setVisible(
                                text == "Custom"
                        )
                )

                return frame

        def _create_pv_capacity_container(self) -> QWidget:
                label = QLabel("PV installed capacity")
                label.setStyleSheet(
                        "color: #cfcfcf; background: transparent; "
                        "border: none;"
                )
                label.setFont(QFont("Arial", 12, QFont.Bold))

                container = QWidget()
                container.setStyleSheet("background: transparent; border: none;")

                layout = QVBoxLayout()
                layout.setContentsMargins(0, 0, 0, 0)
                layout.setSpacing(3)
                container.setLayout(layout)

                layout.addWidget(label)
                layout.addWidget(self.pv_capacity_dropdown)
                layout.addWidget(self.pv_capacity_custom_input)

                return container

        def _create_base_section_frame(self) -> QFrame:
                frame = QFrame()
                frame.setStyleSheet(
                        """
                        QFrame {
                                background-color: #111111;
                                border: 2px solid #cfcfcf;
                        }
                        """
                )
                return frame

        def _add_grid_form_item(
                self,
                grid: QGridLayout,
                row: int,
                column: int,
                label_text: str,
                widget: QWidget,
        ) -> None:
                label, input_widget = self._create_form_item(
                        label_text,
                        widget,
                )
                container = self._create_existing_form_container(
                        label,
                        input_widget,
                )
                grid.addWidget(
                        container,
                        row,
                        column,
                        alignment=Qt.AlignTop,
                )

        def _create_form_item(
                self,
                label_text: str,
                widget: QWidget,
        ) -> tuple[QLabel, QWidget]:
                label = QLabel(label_text)
                label.setStyleSheet(
                        "color: #cfcfcf; background: transparent; "
                        "border: none;"
                )
                label.setFont(QFont("Arial", 12, QFont.Bold))

                return label, widget

        def _create_existing_form_container(
                self,
                label: QLabel,
                widget: QWidget,
        ) -> QWidget:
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

        def _remove_price_fields_from_layouts(self) -> None:
                self.main_grid.removeWidget(self.price1_container)
                self.main_grid.removeWidget(self.price2_container)
                self.main_grid.removeWidget(self.price3_container)

                self.tri_prices_layout.removeWidget(self.price1_container)
                self.tri_prices_layout.removeWidget(self.price2_container)
                self.tri_prices_layout.removeWidget(self.price3_container)

                self.price1_container.hide()
                self.price2_container.hide()
                self.price3_container.hide()
                self.tri_prices_row.hide()

        def _update_price_fields_visibility(self) -> None:
                is_fixed = self.tariff_type_dropdown.currentText() == "Fixed"
                tariff_period = self.tariff_period_dropdown.currentText()

                is_bi_hourly = "Bi-hourly" in tariff_period
                is_tri_hourly = "Tri-hourly" in tariff_period

                self._remove_price_fields_from_layouts()

                if not is_fixed:
                        return

                if tariff_period == "Simple":
                        self.price1_label.setText("Energy price")

                        self.main_grid.addWidget(
                                self.price1_container,
                                2,
                                0,
                                alignment=Qt.AlignTop,
                        )
                        self.price1_container.show()

                elif is_bi_hourly:
                        self.price1_label.setText("Off-peak price")
                        self.price2_label.setText("Peak price")

                        self.main_grid.addWidget(
                                self.price1_container,
                                2,
                                0,
                                alignment=Qt.AlignTop,
                        )
                        self.main_grid.addWidget(
                                self.price2_container,
                                2,
                                1,
                                alignment=Qt.AlignTop,
                        )

                        self.price1_container.show()
                        self.price2_container.show()

                elif is_tri_hourly:
                        self.price1_label.setText("Off-peak price")
                        self.price2_label.setText("Mid-peak price")
                        self.price3_label.setText("Peak price")

                        self.tri_prices_layout.addWidget(
                                self.price1_container,
                                0,
                                0,
                        )
                        self.tri_prices_layout.addWidget(
                                self.price2_container,
                                0,
                                1,
                        )
                        self.tri_prices_layout.addWidget(
                                self.price3_container,
                                0,
                                2,
                        )

                        self.tri_prices_layout.setColumnStretch(0, 1)
                        self.tri_prices_layout.setColumnStretch(1, 1)
                        self.tri_prices_layout.setColumnStretch(2, 1)

                        self.price1_container.show()
                        self.price2_container.show()
                        self.price3_container.show()
                        self.tri_prices_row.show()

        def _create_dropdown(
                self,
                items: list[str],
                max_visible: int = 4,
        ) -> TouchDropdown:
                return TouchDropdown(
                        items,
                        max_visible_items=max_visible,
                )
        
        def open_virtual_keyboard(self):
                if self.keyboard_process is None:
                        try:
                                self.keyboard_process = subprocess.Popen(
                                        ["squeekboard"]
                                )
                        except FileNotFoundError:
                                pass

        def close_virtual_keyboard(self):
                if self.keyboard_process:
                        self.keyboard_process.terminate()
                        self.keyboard_process = None

        def _create_text_input(self, placeholder: str) -> QLineEdit:
                input_box = QLineEdit()

                input_box.setFixedHeight(30)
                input_box.setPlaceholderText(placeholder)

                original_focus_in = input_box.focusInEvent

                def custom_focus_in(event):
                        self.open_virtual_keyboard()
                        original_focus_in(event)

                input_box.focusInEvent = custom_focus_in

                original_focus_out = input_box.focusOutEvent

                def custom_focus_out(event):
                        self.close_virtual_keyboard()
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

        def load_energy_profile_payload(self, payload: dict) -> None:
                self.tariff_type_dropdown.setCurrentText(
                        payload.get("tariff_type", "Fixed")
                )
                self.tariff_period_dropdown.setCurrentText(
                        payload.get("tariff_period", "Simple")
                )
                self.energy_supplier_dropdown.setCurrentText(
                        payload.get(
                                "supplier",
                                self.ENERGY_SUPPLIERS[0],
                        )
                )
                self.contracted_power_dropdown.setCurrentText(
                        payload.get(
                                "contracted_power",
                                self.CONTRACTED_POWER_OPTIONS[0],
                        )
                )

                pv_value = payload.get("pv", "")
                pv_value_with_unit = (
                        f"{pv_value} W"
                        if pv_value and not str(pv_value).endswith("W")
                        else str(pv_value)
                )

                if pv_value_with_unit in self.PV_CAPACITY_OPTIONS:
                        self.pv_capacity_dropdown.setCurrentText(
                                pv_value_with_unit
                        )
                        self.pv_capacity_custom_input.clear()
                        self.pv_capacity_custom_input.hide()
                elif pv_value:
                        self.pv_capacity_dropdown.setCurrentText("Custom")
                        self.pv_capacity_custom_input.setText(str(pv_value))
                        self.pv_capacity_custom_input.show()

                self.postal_code_input.setText(payload.get("local", ""))

                self.price1_input.setText(payload.get("price1", ""))
                self.price2_input.setText(payload.get("price2", ""))
                self.price3_input.setText(payload.get("price3", ""))

                self._update_price_fields_visibility()

        def get_energy_profile_payload(self) -> dict:
                def get_value(
                        dropdown,
                        custom_input,
                        suffix_to_remove="",
                ):
                        value = dropdown.currentText()

                        if value == "Custom":
                                return custom_input.text().strip()

                        return value.replace(suffix_to_remove, "").strip()

                return {
                        "tariff_type": self.tariff_type_dropdown.currentText(),
                        "tariff_period": self.tariff_period_dropdown.currentText(),
                        "supplier": self.energy_supplier_dropdown.currentText(),
                        "contracted_power": (
                                self.contracted_power_dropdown.currentText()
                        ),
                        "price1": self.price1_input.text().strip(),
                        "price2": self.price2_input.text().strip(),
                        "price3": self.price3_input.text().strip(),
                        "local": self.postal_code_input.text().strip(),
                        "pv": get_value(
                                self.pv_capacity_dropdown,
                                self.pv_capacity_custom_input,
                                " W",
                        ),
                }

        def close_all_dropdowns(self) -> None:
                dropdowns = [
                        self.tariff_type_dropdown,
                        self.tariff_period_dropdown,
                        self.contracted_power_dropdown,
                        self.energy_supplier_dropdown,
                        self.pv_capacity_dropdown,
                ]

                for dropdown in dropdowns:
                        dropdown.close_popup()

        def hideEvent(self, event) -> None:
                self.close_all_dropdowns()
                self.close_virtual_keyboard()
                super().hideEvent(event)

        def _create_menu_button(self, text: str) -> QPushButton:
                button = QPushButton(text)

                button.setCursor(Qt.PointingHandCursor)
                is_nav_button = (
                        text == "< PREV"
                        or text == "NEXT >"
                        or text == "LOAD SHAPING >"
                )
                if is_nav_button:
                        button.setFixedHeight(32)

                        button.setStyleSheet(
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

                else:
                        button.setFixedSize(190, 48)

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
        
        def update_timestamp(self, timestamp: str) -> None:
                self.top_bar_widget.set_timestamp(timestamp)