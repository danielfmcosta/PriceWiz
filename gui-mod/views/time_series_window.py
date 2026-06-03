from __future__ import annotations

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, Signal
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
from views.components.top_bar import TopBar


class RangeDropdown(QWidget):
        currentTextChanged = Signal(str)

        VALID_RANGES = {"6h", "12h", "18h", "24h", "48h", "72h"}

        def __init__(self) -> None:
                super().__init__()

                self._current_text = "24h"

                layout = QHBoxLayout()
                layout.setContentsMargins(0, 0, 0, 0)
                layout.setSpacing(0)
                self.setLayout(layout)

                self.button = QPushButton(self._current_text)
                self.button.setCursor(Qt.PointingHandCursor)
                self.button.setFixedSize(96, 34)
                self.button.setStyleSheet(
                        """
                        QPushButton {
                                color: white;
                                background-color: #121212;
                                border: 1px solid #4a4a4a;
                                border-radius: 8px;
                                padding: 0px 24px 0px 24px;
                                font-size: 16px;
                                font-weight: 500;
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
                                font-size: 15px;
                        }
                        QMenu::item {
                                padding: 8px 22px 8px 22px;
                                background-color: transparent;
                        }
                        QMenu::item:selected {
                                background-color: #2b2b2b;
                        }
                        """
                )

                self.action_6h = self.menu.addAction("6h")
                self.action_12h = self.menu.addAction("12h")
                self.action_18h = self.menu.addAction("18h")
                self.action_24h = self.menu.addAction("24h")
                self.action_48h = self.menu.addAction("48h")
                self.action_72h = self.menu.addAction("72h")

                self.action_6h.triggered.connect(
                        lambda: self.setCurrentText("6h")
                )
                self.action_12h.triggered.connect(
                        lambda: self.setCurrentText("12h")
                )
                self.action_18h.triggered.connect(
                        lambda: self.setCurrentText("18h")
                )
                self.action_24h.triggered.connect(
                        lambda: self.setCurrentText("24h")
                )
                self.action_48h.triggered.connect(
                        lambda: self.setCurrentText("48h")
                )
                self.action_72h.triggered.connect(
                        lambda: self.setCurrentText("72h")
                )

        def _show_menu(self) -> None:
                popup_pos = self.button.mapToGlobal(
                        QPoint(0, self.button.height() + 2)
                )
                self.menu.exec(popup_pos)

        def currentText(self) -> str:
                return self._current_text

        def setCurrentText(self, text: str) -> None:
                if text not in self.VALID_RANGES:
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

                arrow_x = self.button.x() + self.button.width() - 12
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
        LEFT_MARGIN = 64
        RIGHT_MARGIN = 20
        TOP_MARGIN = 14
        BOTTOM_MARGIN = 46
        BAR_COUNT = 24

        def __init__(self) -> None:
                super().__init__()

                self._bars: list[BarChartEntry] = []
                self._ylim: list[float] = [0.0, 1.0]
                self._pv_series: list[float] = []
                self._consumption_series: list[float] = []
                self._show_pv = True
                self._show_consumption = True
                self.setFixedSize(740, 320)

        def set_bars(self, bars: list[BarChartEntry]) -> None:
                self._bars = bars[: self.BAR_COUNT]
                self.update()

        def set_ylim(self, ylim: list[float]) -> None:
                if len(ylim) == 2:
                        self._ylim = [float(ylim[0]), float(ylim[1])]

                self.update()

        def set_pv_series(self, pv_series: list[float]) -> None:
                self._pv_series = [
                        float(value)
                        for value in pv_series
                ]
                self.update()

        def set_consumption_series(
                self,
                consumption_series: list[float],
        ) -> None:
                self._consumption_series = [
                        float(value)
                        for value in consumption_series
                ]
                self.update()

        def set_show_pv(self, show: bool) -> None:
                self._show_pv = show
                self.update()

        def set_show_consumption(self, show: bool) -> None:
                self._show_consumption = show
                self.update()

        def paintEvent(self, event) -> None:
                super().paintEvent(event)

                painter = QPainter(self)
                painter.setRenderHint(QPainter.Antialiasing)

                left_margin = self.LEFT_MARGIN
                right_margin = self.RIGHT_MARGIN
                top_margin = self.TOP_MARGIN
                bottom_margin = self.BOTTOM_MARGIN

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

                min_value = self._ylim[0]
                max_value = self._ylim[1]

                if max_value <= min_value:
                        max_value = min_value + 1.0

                value_range = max_value - min_value

                slot_count = self.BAR_COUNT
                slot_width = chart_width / slot_count
                bar_width = min(34.0, slot_width * 0.82)
                base_y = top_margin + chart_height

                first_bar_x = (
                        left_margin
                        + (slot_width - bar_width) / 2.0
                )
                label_x = max(2, int(first_bar_x - 85))

                label_pen = QPen(QColor("#d6d6d6"))
                label_pen.setWidthF(1.0)
                painter.setPen(label_pen)
                painter.setFont(QFont("Arial", 15))

                baseline_y = int(base_y)
                top_label_y = int(top_margin + 7)

                painter.drawText(label_x, baseline_y, f"{min_value:.3f}")
                painter.drawText(label_x, top_label_y, f"{max_value:.3f}")
                
                dash_pen = QPen(QColor("#8a8a8a"))
                dash_pen.setStyle(Qt.DashLine)
                dash_pen.setWidthF(1.0)

                painter.setPen(dash_pen)

                painter.drawLine(
                        left_margin,
                        top_margin,
                        self.width() - right_margin,
                        top_margin,
                )

                painter.drawLine(
                        left_margin,
                        base_y,
                        self.width() - right_margin,
                        base_y,
                )

                for index in range(slot_count):
                        x = (
                                left_margin
                                + index * slot_width
                                + (slot_width - bar_width) / 2.0
                        )

                        if index < len(self._bars):
                                bar = self._bars[index]

                                try:
                                        value = float(bar.value)
                                except ValueError:
                                        value = min_value

                                normalized = (
                                        (value - min_value) / value_range
                                )
                                normalized = max(
                                        0.0,
                                        min(1.0, normalized),
                                )

                                bar_height = max(
                                        26.0,
                                        chart_height * normalized,
                                )
                                y = base_y - bar_height

                                painter.setPen(Qt.NoPen)
                                painter.setBrush(
                                        QColor(self._map_bar_color(bar.color))
                                )
                                painter.drawRoundedRect(
                                        QRectF(
                                                x,
                                                y,
                                                bar_width,
                                                bar_height,
                                        ),
                                        6.0,
                                        6.0,
                                )
                        else:
                                placeholder_height = chart_height * 0.24
                                y = base_y - placeholder_height

                                painter.setPen(Qt.NoPen)
                                painter.setBrush(QColor("#1f1f1f"))
                                painter.drawRoundedRect(
                                        QRectF(
                                                x,
                                                y,
                                                bar_width,
                                                placeholder_height,
                                        ),
                                        6.0,
                                        6.0,
                                )

                if self._show_pv:
                        self._draw_pv_line(
                                painter=painter,
                                left_margin=left_margin,
                                right_margin=right_margin,
                                top_margin=top_margin,
                                chart_width=chart_width,
                                chart_height=chart_height,
                                base_y=base_y,
                        )

                if self._show_consumption:
                        self._draw_consumption_line(
                                painter=painter,
                                left_margin=left_margin,
                                right_margin=right_margin,
                                top_margin=top_margin,
                                chart_width=chart_width,
                                chart_height=chart_height,
                                base_y=base_y,
                        )

                painter.end()

        def _draw_pv_line(
                self,
                painter: QPainter,
                left_margin: int,
                right_margin: int,
                top_margin: int,
                chart_width: int,
                chart_height: int,
                base_y: float,
        ) -> None:
                if not self._pv_series:
                        return

                visible_values = self._pv_series[: self.BAR_COUNT]

                if len(visible_values) < 2:
                        return

                max_pv = max(visible_values)

                if max_pv <= 0:
                        return

                slot_width = chart_width / self.BAR_COUNT

                points: list[QPointF] = []

                for index, value in enumerate(visible_values):
                        normalized = value / max_pv
                        normalized = max(0.0, min(1.0, normalized))

                        x = (
                                left_margin
                                + index * slot_width
                                + slot_width / 2.0
                        )
                        y = base_y - chart_height * normalized

                        points.append(QPointF(x, y))

                pv_pen = QPen(QColor("#00bfff"))
                pv_pen.setWidthF(3.0)
                pv_pen.setCapStyle(Qt.RoundCap)
                pv_pen.setJoinStyle(Qt.RoundJoin)

                painter.setPen(pv_pen)
                painter.setBrush(Qt.NoBrush)

                for index in range(len(points) - 1):
                        painter.drawLine(points[index], points[index + 1])

        def _draw_consumption_line(
                self,
                painter: QPainter,
                left_margin: int,
                right_margin: int,
                top_margin: int,
                chart_width: int,
                chart_height: int,
                base_y: float,
        ) -> None:
                if not self._consumption_series:
                        return

                visible_values = self._consumption_series[: self.BAR_COUNT]

                if len(visible_values) < 2:
                        return

                max_consumption = max(visible_values)

                if max_consumption <= 0:
                        return

                slot_width = chart_width / self.BAR_COUNT

                points: list[QPointF] = []

                for index, value in enumerate(visible_values):
                        normalized = value / max_consumption
                        normalized = max(0.0, min(1.0, normalized))

                        x = (
                                left_margin
                                + index * slot_width
                                + slot_width / 2.0
                        )
                        y = base_y - chart_height * normalized

                        points.append(QPointF(x, y))

                consumption_pen = QPen(QColor("#c084fc"))
                consumption_pen.setWidthF(3.0)
                consumption_pen.setCapStyle(Qt.RoundCap)
                consumption_pen.setJoinStyle(Qt.RoundJoin)

                painter.setPen(consumption_pen)
                painter.setBrush(Qt.NoBrush)

                for index in range(len(points) - 1):
                        painter.drawLine(points[index], points[index + 1])

        @staticmethod
        def _map_bar_color(color_name: str) -> str:
                color_map = {
                        "green": "#00d96f",
                        "yellow": "#f1c40f",
                        "red": "#ff4d4d",
                        "blue": "#4a90e2",
                }

                return color_map.get(color_name.lower(), "#39d07a")


class TimeAxisRow(QWidget):
        def __init__(self) -> None:
                super().__init__()

                self._bars: list[BarChartEntry] = []
                self._range_text = "24h"
                self.setFixedSize(740, 34)

        def set_range(self, range_text: str) -> None:
                self._range_text = range_text
                self.update()

        def set_bars(self, bars: list[BarChartEntry]) -> None:
                self._bars = bars[: ForecastBarChart.BAR_COUNT]
                self.update()

        @staticmethod
        def _hour_label_from_timestamp(timestamp_label: str) -> str:
                text = timestamp_label.strip()

                if ":" in text:
                        hour_part = text.split(":", 1)[0].strip()
                else:
                        hour_part = text.strip()

                try:
                        hour_int = int(hour_part)
                        return f"{hour_int:02d}h"
                except ValueError:
                        return text

        @staticmethod
        def _hour_key_from_timestamp(timestamp_label: str) -> str:
                text = timestamp_label.strip()

                if ":" in text:
                        return text.split(":", 1)[0].strip()

                return text

        @staticmethod
        def _is_full_hour_timestamp(timestamp_label: str) -> bool:
                text = timestamp_label.strip()

                if ":" not in text:
                        return True

                parts = text.split(":", 1)
                minute_part = parts[1].strip()

                return minute_part == "00"

        def _should_draw_label(
                self,
                index: int,
                timestamp_label: str,
        ) -> bool:
                if (
                        self._range_text == "6h"
                        and not self._is_full_hour_timestamp(timestamp_label)
                ):
                        return False

                if self._range_text in {"12h", "18h", "24h"}:
                        hour_key = self._hour_key_from_timestamp(timestamp_label)

                        try:
                                hour_int = int(hour_key)
                        except ValueError:
                                return False

                        return hour_int % 2 == 0

                if self._range_text in {"48h", "72h"}:
                        return index % 2 == 0

                return True

        def paintEvent(self, event) -> None:
                super().paintEvent(event)

                painter = QPainter(self)
                painter.setRenderHint(QPainter.Antialiasing)
                painter.setRenderHint(QPainter.TextAntialiasing)

                left_margin = ForecastBarChart.LEFT_MARGIN
                right_margin = ForecastBarChart.RIGHT_MARGIN
                slot_count = ForecastBarChart.BAR_COUNT
                inner_width = self.width() - left_margin - right_margin
                slot_width = inner_width / slot_count

                painter.setPen(QColor("white"))
                painter.setFont(QFont("Arial", 12))

                previous_hour_key: str | None = None

                for index in range(slot_count):
                        if index >= len(self._bars):
                                continue

                        timestamp_label = self._bars[index].timestamp_label

                        if not self._should_draw_label(index, timestamp_label):
                                continue

                        display_label = self._hour_label_from_timestamp(
                                timestamp_label
                        )

                        current_hour_key = self._hour_key_from_timestamp(
                                timestamp_label
                        )

                        if self._range_text in {"6h", "12h", "18h", "24h"}:
                                if current_hour_key == previous_hour_key:
                                        continue

                                previous_hour_key = current_hour_key

                        label_width = slot_width * 2.4

                        x = (
                                left_margin
                                + index * slot_width
                                - (label_width - slot_width) / 2
                        )

                        x = max(0, min(x, self.width() - label_width))

                        text_rect = QRectF(
                                x,
                                0,
                                label_width,
                                self.height(),
                        )

                        painter.drawText(
                                text_rect,
                                Qt.AlignHCenter | Qt.AlignTop,
                                display_label,
                        )

                painter.end()


class TimeSeriesWindow(QWidget):
        def __init__(self) -> None:
                super().__init__()

                self.setMinimumSize(320, 240)
                self.setObjectName("timeSeriesWindow")
                self._setup_ui()

        def _setup_ui(self) -> None:
                self.setStyleSheet("background-color: black;")

                main_layout = QVBoxLayout()
                main_layout.setContentsMargins(16, 14, 16, 14)
                main_layout.setSpacing(0)
                self.setLayout(main_layout)

                main_layout.addLayout(self._build_top_bar())
                main_layout.addStretch(1)
                main_layout.addLayout(self._build_title_row())
                main_layout.addSpacing(14)

                self.chart_widget = ForecastBarChart()
                main_layout.addWidget(
                        self.chart_widget,
                        alignment=Qt.AlignHCenter,
                )

                main_layout.addSpacing(-10)

                self.time_axis = TimeAxisRow()
                main_layout.addWidget(
                        self.time_axis,
                        alignment=Qt.AlignHCenter,
                )

                main_layout.addStretch(2)
                main_layout.addLayout(self._build_bottom_row())

        def _build_top_bar(self) -> QHBoxLayout:
                self.top_bar_widget = TopBar()

                self.settings_button = self.top_bar_widget.settings_button

                layout = QHBoxLayout()
                layout.setContentsMargins(0, 0, 0, 0)
                layout.setSpacing(0)

                layout.addWidget(self.top_bar_widget)

                return layout

        def _build_title_row(self) -> QHBoxLayout:
                layout = QHBoxLayout()
                layout.setContentsMargins(0, 0, 0, 0)

                self.title_label = QLabel("Next 24h Price")
                self.title_label.setStyleSheet(
                        "color: white; background: transparent;"
                )
                self.title_label.setFont(QFont("Arial", 28))

                self.range_dropdown = RangeDropdown()
                self.range_dropdown.setFixedWidth(96)

                self.unit_label = QLabel("€/kWh")
                self.unit_label.setStyleSheet(
                        "color: white; background: transparent;"
                )
                self.unit_label.setFont(QFont("Arial", 14))

                unit_container = QWidget()
                unit_container.setFixedWidth(96)
                unit_container.setStyleSheet("background: transparent;")

                unit_layout = QVBoxLayout()
                unit_layout.setContentsMargins(18, 14, 0, 0)
                unit_container.setLayout(unit_layout)

                unit_layout.addWidget(self.unit_label)

                left_spacer = unit_container

                layout.addWidget(left_spacer)

                layout.addStretch()
                layout.addWidget(
                        self.title_label,
                        alignment=Qt.AlignCenter,
                )
                layout.addStretch()

                layout.addWidget(
                        self.range_dropdown,
                        alignment=Qt.AlignRight | Qt.AlignVCenter,
                )

                return layout

        def _build_bottom_row(self) -> QHBoxLayout:
                layout = QHBoxLayout()
                layout.setContentsMargins(0, 0, 0, 0)
                layout.setSpacing(0)

                self.prev_button = QPushButton("< PREV")
                self.next_button = QPushButton("NEXT >")

                self.pv_toggle_button = QPushButton("PV")
                self.consumption_toggle_button = QPushButton("CONSUMPTION")

                for button in [
                        self.pv_toggle_button,
                        self.consumption_toggle_button,
                ]:
                        button.setCheckable(True)
                        button.setChecked(True)
                        button.setCursor(Qt.PointingHandCursor)
                        button.setFixedSize(100, 32)

                        button.setStyleSheet(
                                """
                                QPushButton {
                                        color: white;
                                        background-color: #121212;
                                        border: 1px solid #4a4a4a;
                                        border-radius: 6px;
                                        font-size: 12px;
                                }

                                QPushButton:checked {
                                        background-color: #2b2b2b;
                                        border: 1px solid #8a8a8a;
                                }

                                QPushButton:unchecked {
                                        color: #777777;
                                        background-color: transparent;
                                        border: 1px solid #333333;
                                }
                                """
                        )

                self.pv_toggle_button.toggled.connect(
                        self.chart_widget.set_show_pv
                )

                self.consumption_toggle_button.toggled.connect(
                        self.chart_widget.set_show_consumption
                )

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
                QPushButton:disabled {
                        color: #6d6d6d;
                }
                """

                self.prev_button.setStyleSheet(button_style)
                self.next_button.setStyleSheet(button_style)

                self.prev_button.setCursor(Qt.PointingHandCursor)
                self.next_button.setCursor(Qt.ArrowCursor)
                self.next_button.setEnabled(False)

                self.prev_button.setFixedHeight(30)
                self.next_button.setFixedHeight(30)

                layout.addWidget(
                        self.prev_button,
                        alignment=Qt.AlignLeft | Qt.AlignBottom,
                )

                layout.addStretch()

                layout.addWidget(
                        self.pv_toggle_button,
                        alignment=Qt.AlignVCenter,
                )

                layout.addSpacing(10)

                layout.addWidget(
                        self.consumption_toggle_button,
                        alignment=Qt.AlignVCenter,
                )

                layout.addStretch()

                layout.addWidget(
                        self.next_button,
                        alignment=Qt.AlignRight | Qt.AlignBottom,
                )

                return layout

        def update_chart(
                self,
                bars: list[BarChartEntry],
                range_text: str,
                ylim: list[float],
                pv_series: list[float] | None = None,
                consumption_series: list[float] | None = None,
        ) -> None:
                self.chart_widget.set_ylim(ylim)
                self.chart_widget.set_bars(bars)
                self.chart_widget.set_pv_series(pv_series or [])
                self.chart_widget.set_consumption_series(consumption_series or [])
                self.time_axis.set_bars(bars)
                self.time_axis.set_range(range_text)
                self._update_labels(range_text)

        def _update_labels(self, range_text: str) -> None:
                if range_text == "6h":
                        self.title_label.setText("Next 6h Price")
                elif range_text == "12h":
                        self.title_label.setText("Next 12h Price")
                elif range_text == "18h":
                        self.title_label.setText("Next 18h Price")
                elif range_text == "24h":
                        self.title_label.setText("Next 24h Price")
                elif range_text == "48h":
                        self.title_label.setText("Next 48h Price")
                elif range_text == "72h":
                        self.title_label.setText("Next 72h Price")
        
        def update_timestamp(self, timestamp: str) -> None:
                self.top_bar_widget.set_timestamp(timestamp)