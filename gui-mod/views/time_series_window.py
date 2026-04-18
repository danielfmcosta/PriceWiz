from __future__ import annotations

from PySide6.QtCore import QPoint, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from models.payload import BarChartEntry
from views.components.top_bar import BatteryIcon, WifiIcon


class RangeDropdown(QWidget):
    currentTextChanged = Signal(str)

    def __init__(self) -> None:
        super().__init__()

        self._current_text = "24h"

        layout = QHBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.setLayout(layout)

        self.button = QPushButton(self._current_text)
        self.button.setCursor(Qt.PointingHandCursor)
        self.button.setFixedSize(60, 22)
        self.button.setStyleSheet(
            """
            QPushButton {
                color: white;
                background-color: #121212;
                border: 1px solid #4a4a4a;
                border-radius: 5px;
                padding: 0px 14px 0px 8px;
                font-size: 12px;
                text-align: center;
            }
            QPushButton:hover {
                background-color: #171717;
                border: 1px solid #666666;
            }
            QPushButton:pressed {
                background-color: #1b1b1b;
            }
            """
        )
        self.button.clicked.connect(self._show_menu)

        layout.addWidget(self.button)

        self.menu = QMenu(self)
        self.menu.setStyleSheet(
            """
            QMenu {
                background-color: #121212;
                color: white;
                border: 1px solid #4a4a4a;
                padding: 4px 0px;
            }
            QMenu::item {
                padding: 6px 16px 6px 12px;
                background-color: transparent;
            }
            QMenu::item:selected {
                background-color: #2b2b2b;
            }
            """
        )

        self.action_3h = self.menu.addAction("3h")
        self.action_6h = self.menu.addAction("6h")
        self.action_12h = self.menu.addAction("12h")
        self.action_18h = self.menu.addAction("18h")
        self.action_24h = self.menu.addAction("24h")

        self.action_3h.triggered.connect(lambda: self.setCurrentText("3h"))
        self.action_6h.triggered.connect(lambda: self.setCurrentText("6h"))
        self.action_12h.triggered.connect(lambda: self.setCurrentText("12h"))
        self.action_18h.triggered.connect(lambda: self.setCurrentText("18h"))
        self.action_24h.triggered.connect(lambda: self.setCurrentText("24h"))

    def _show_menu(self) -> None:
        popup_pos = self.button.mapToGlobal(QPoint(0, self.button.height() + 2))
        self.menu.exec(popup_pos)

    def currentText(self) -> str:
        return self._current_text

    def setCurrentText(self, text: str) -> None:
        if text not in {"3h", "6h", "12h", "18h", "24h"}:
            return

        if text == self._current_text:
            self.button.setText(text)
            self.update()
            return

        self._current_text = text
        self.button.setText(text)
        self.currentTextChanged.emit(text)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)

        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        arrow_x = self.button.x() + self.button.width() - 9
        arrow_y = self.button.y() + (self.button.height() // 2) + 1

        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("white"))

        triangle = [
            QPoint(arrow_x - 4, arrow_y - 2),
            QPoint(arrow_x + 4, arrow_y - 2),
            QPoint(arrow_x, arrow_y + 3),
        ]
        painter.drawPolygon(triangle)
        painter.end()


class ForecastBarChart(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._bars: list[BarChartEntry] = []
        self.setFixedSize(292, 122)

    def set_bars(self, bars: list[BarChartEntry]) -> None:
        self._bars = bars[:12]
        self.update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)

        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        left_margin = 28
        right_margin = 10
        top_margin = 8
        bottom_margin = 26

        chart_width = self.width() - left_margin - right_margin
        chart_height = self.height() - top_margin - bottom_margin

        if chart_width <= 0 or chart_height <= 0:
            return

        real_values: list[float] = []
        for bar in self._bars:
            try:
                real_values.append(float(bar.value))
            except ValueError:
                real_values.append(0.0)

        max_value = max(real_values) if real_values else 1.0
        if max_value <= 0:
            max_value = 1.0

        slot_count = 12
        slot_width = chart_width / slot_count
        bar_width = min(18.0, slot_width * 0.68)
        base_y = top_margin + chart_height

        first_bar_value = real_values[0] if real_values else 0.0
        first_bar_normalized = first_bar_value / max_value if max_value > 0 else 0.0
        first_bar_height = max(12.0, chart_height * first_bar_normalized * 0.88) if real_values else 12.0
        first_bar_top_y = base_y - first_bar_height

        first_bar_x = left_margin + (slot_width - bar_width) / 2.0
        label_x = max(2, int(first_bar_x - 34))

        label_pen = QPen(QColor("#d6d6d6"))
        label_pen.setWidthF(1.0)
        painter.setPen(label_pen)

        baseline_y = int(base_y)
        top_label_y = int(first_bar_top_y + 4)

        painter.drawText(label_x, baseline_y, "0.00")
        painter.drawText(label_x, top_label_y, f"{first_bar_value:.2f}")

        for index in range(slot_count):
            x = left_margin + index * slot_width + (slot_width - bar_width) / 2.0

            if index < len(self._bars):
                bar = self._bars[index]
                try:
                    value = float(bar.value)
                except ValueError:
                    value = 0.0

                normalized = value / max_value if max_value > 0 else 0.0
                bar_height = max(12.0, chart_height * normalized * 0.88)
                y = base_y - bar_height

                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(self._map_bar_color(bar.color)))
                painter.drawRoundedRect(QRectF(x, y, bar_width, bar_height), 3.2, 3.2)
            else:
                placeholder_height = chart_height * (0.24 + 0.045 * (index % 4))
                y = base_y - placeholder_height

                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor("#1f1f1f"))
                painter.drawRoundedRect(QRectF(x, y, bar_width, placeholder_height), 3.2, 3.2)

        painter.end()

    @staticmethod
    def _map_bar_color(color_name: str) -> str:
        color_map = {
            "green": "#39d07a",
            "yellow": "#e0b81f",
            "red": "#ef5a4c",
            "blue": "#4a90e2",
        }
        return color_map.get(color_name.lower(), "#39d07a")


class TimeSeriesWindow(QWidget):
    def __init__(self) -> None:
        super().__init__()

        self.setFixedSize(320, 240)
        self.setObjectName("timeSeriesWindow")
        self._setup_ui()

    def _setup_ui(self) -> None:
        self.setStyleSheet("background-color: black;")

        main_layout = QVBoxLayout()
        main_layout.setContentsMargins(8, 6, 8, 6)
        main_layout.setSpacing(2)
        self.setLayout(main_layout)

        main_layout.addLayout(self._build_top_bar())
        main_layout.addSpacing(2)
        main_layout.addLayout(self._build_title_row())
        main_layout.addSpacing(2)

        self.chart_widget = ForecastBarChart()
        main_layout.addWidget(self.chart_widget, alignment=Qt.AlignHCenter)

        main_layout.addSpacing(0)
        main_layout.addLayout(self._build_labels_row())

        main_layout.addStretch()
        main_layout.addLayout(self._build_bottom_row())

    def _build_top_bar(self) -> QHBoxLayout:
        layout = QHBoxLayout()
        layout.setContentsMargins(4, 0, 4, 0)
        layout.setSpacing(4)

        self.wifi_icon = WifiIcon()
        self.battery_icon = BatteryIcon()

        layout.addWidget(self.wifi_icon, alignment=Qt.AlignLeft | Qt.AlignTop)
        layout.addWidget(self.battery_icon, alignment=Qt.AlignLeft | Qt.AlignTop)
        layout.addStretch()

        self.range_dropdown = RangeDropdown()
        layout.addWidget(self.range_dropdown, alignment=Qt.AlignRight | Qt.AlignTop)

        return layout

    def _build_title_row(self) -> QHBoxLayout:
        layout = QHBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)

        self.title_label = QLabel("Price 24h Forecast")
        self.title_label.setStyleSheet("color: white; background: transparent;")
        self.title_label.setFont(QFont("Arial", 16))

        layout.addStretch()
        layout.addWidget(self.title_label)
        layout.addStretch()

        return layout

    def _build_labels_row(self) -> QHBoxLayout:
        layout = QHBoxLayout()
        layout.setContentsMargins(28, -4, 22, 0)
        layout.setSpacing(0)

        self.start_label = QLabel("Now")
        self.middle_label = QLabel("+12h")
        self.end_label = QLabel("+24h")

        self.start_label.setStyleSheet("color: white; background: transparent;")
        self.middle_label.setStyleSheet("color: white; background: transparent;")
        self.end_label.setStyleSheet("color: white; background: transparent;")

        self.start_label.setFont(QFont("Arial", 11))
        self.middle_label.setFont(QFont("Arial", 11))
        self.end_label.setFont(QFont("Arial", 11))

        layout.addWidget(self.start_label, alignment=Qt.AlignLeft)
        layout.addStretch()
        layout.addWidget(self.middle_label, alignment=Qt.AlignCenter)
        layout.addStretch()
        layout.addWidget(self.end_label, alignment=Qt.AlignRight)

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
            font-size: 12px;
            padding: 0px;
        }
        QPushButton:hover {
            color: #dddddd;
        }
        QPushButton:disabled {
            color: #6d6d6d;
        }
        """

        self.prev_button.setStyleSheet(button_style)
        self.next_button.setStyleSheet(button_style)

        self.prev_button.setCursor(Qt.PointingHandCursor)
        self.next_button.setCursor(Qt.ArrowCursor)
        self.next_button.setEnabled(False)

        self.prev_button.setFixedHeight(20)
        self.next_button.setFixedHeight(20)

        layout.addWidget(self.prev_button, alignment=Qt.AlignLeft | Qt.AlignBottom)
        layout.addStretch()
        layout.addWidget(self.next_button, alignment=Qt.AlignRight | Qt.AlignBottom)

        return layout

    def update_chart(self, bars: list[BarChartEntry], range_text: str) -> None:
        self.chart_widget.set_bars(bars)
        self._update_labels(range_text)

    def _update_labels(self, range_text: str) -> None:
        if range_text == "3h":
            self.title_label.setText("Price 3h Forecast")
            self.start_label.setText("Now")
            self.middle_label.setText("+1.5h")
            self.end_label.setText("+3h")

        elif range_text == "6h":
            self.title_label.setText("Price 6h Forecast")
            self.start_label.setText("Now")
            self.middle_label.setText("+3h")
            self.end_label.setText("+6h")

        elif range_text == "12h":
            self.title_label.setText("Price 12h Forecast")
            self.start_label.setText("Now")
            self.middle_label.setText("+6h")
            self.end_label.setText("+12h")

        elif range_text == "18h":
            self.title_label.setText("Price 18h Forecast")
            self.start_label.setText("Now")
            self.middle_label.setText("+9h")
            self.end_label.setText("+18h")

        else:  # 24h
            self.title_label.setText("Price 24h Forecast")
            self.start_label.setText("Now")
            self.middle_label.setText("+12h")
            self.end_label.setText("+24h")