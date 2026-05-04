from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class BarChartEntry:
        """Represents one bar entry sent by the Calculation block.

        Expected protocol format:
                ["10:00", "20.79", "green"]
        """

        timestamp_label: str
        value: str
        color: str

        @classmethod
        def from_raw(cls, raw: Any) -> "BarChartEntry":
                if not isinstance(raw, list):
                        raise TypeError("Each bar chart entry must be a list.")

                if len(raw) != 3:
                        raise ValueError(
                                "Each bar chart entry must contain exactly 3 elements."
                        )

                timestamp_label, value, color = raw

                return cls(
                        timestamp_label=str(timestamp_label),
                        value=str(value),
                        color=str(color),
                )

        def to_raw(self) -> list[str]:
                return [self.timestamp_label, self.value, self.color]


@dataclass(frozen=True)
class PriceWindowPayload:
        """Payload consumed by the GUI.

        The GUI should only consume the final application-state payload.
        """

        timestamp: str
        current_omie_price: str
        current_erse_color: str
        upcoming_sub_label: str
        barchart24: list[BarChartEntry]
        barchart18: list[BarChartEntry]
        barchart12: list[BarChartEntry]
        barchart6: list[BarChartEntry]

        @classmethod
        def from_dict(cls, data: dict[str, Any]) -> "PriceWindowPayload":
                if not isinstance(data, dict):
                        raise TypeError("Payload must be a dictionary.")

                required_fields = (
                        "timestamp",
                        "current_omie_price",
                        "current_erse_color",
                        "upcoming_sub_label",
                        "barchart24",
                        "barchart18",
                        "barchart12",
                        "barchart6",
                )

                missing = [field for field in required_fields if field not in data]
                if missing:
                        raise ValueError(
                                "Missing required payload field(s): "
                                f"{', '.join(missing)}"
                        )

                return cls(
                        timestamp=str(data["timestamp"]),
                        current_omie_price=str(data["current_omie_price"]),
                        current_erse_color=str(data["current_erse_color"]),
                        upcoming_sub_label=str(data["upcoming_sub_label"]),
                        barchart24=cls._parse_chart_field(data["barchart24"]),
                        barchart18=cls._parse_chart_field(data["barchart18"]),
                        barchart12=cls._parse_chart_field(data["barchart12"]),
                        barchart6=cls._parse_chart_field(data["barchart6"]),
                )

        @classmethod
        def mock(cls) -> "PriceWindowPayload":
                return cls.from_dict(
                        {
                                "timestamp": "2026/04/20|10:20",
                                "current_omie_price": "0.062",
                                "current_erse_color": "green",
                                "upcoming_sub_label": "Next price increase at 18:45",
                                "barchart24": [
                                        ["10:00", "0.30", "green"],
                                        ["11:00", "0.31", "green"],
                                        ["12:00", "0.32", "green"],
                                        ["13:00", "0.33", "green"],
                                        ["14:00", "0.34", "yellow"],
                                        ["15:00", "0.35", "yellow"],
                                        ["16:00", "0.36", "yellow"],
                                        ["17:00", "0.37", "yellow"],
                                        ["18:00", "0.38", "red"],
                                        ["19:00", "0.39", "red"],
                                        ["20:00", "0.40", "red"],
                                        ["21:00", "0.41", "red"],
                                        ["22:00", "0.40", "yellow"],
                                        ["23:00", "0.39", "yellow"],
                                        ["00:00", "0.38", "yellow"],
                                        ["01:00", "0.37", "yellow"],
                                        ["02:00", "0.36", "green"],
                                        ["03:00", "0.35", "green"],
                                        ["04:00", "0.34", "green"],
                                        ["05:00", "0.33", "green"],
                                        ["06:00", "0.32", "green"],
                                        ["07:00", "0.31", "green"],
                                        ["08:00", "0.30", "green"],
                                        ["09:00", "0.29", "green"],
                                ],
                                "barchart18": [
                                        ["10:00", "0.30", "green"],
                                        ["10:45", "0.31", "green"],
                                        ["11:30", "0.32", "green"],
                                        ["12:15", "0.33", "green"],
                                        ["13:00", "0.34", "yellow"],
                                        ["13:45", "0.35", "yellow"],
                                        ["14:30", "0.36", "yellow"],
                                        ["15:15", "0.37", "yellow"],
                                        ["16:00", "0.38", "red"],
                                        ["16:45", "0.39", "red"],
                                        ["17:30", "0.40", "red"],
                                        ["18:15", "0.41", "red"],
                                        ["19:00", "0.40", "yellow"],
                                        ["19:45", "0.39", "yellow"],
                                        ["20:30", "0.38", "yellow"],
                                        ["21:15", "0.37", "yellow"],
                                        ["22:00", "0.36", "green"],
                                        ["22:45", "0.35", "green"],
                                        ["23:30", "0.34", "green"],
                                        ["00:15", "0.33", "green"],
                                        ["01:00", "0.32", "green"],
                                        ["01:45", "0.31", "green"],
                                        ["02:30", "0.30", "green"],
                                        ["03:15", "0.29", "green"],
                                ],
                                "barchart12": [
                                        ["10:00", "0.30", "green"],
                                        ["10:30", "0.31", "green"],
                                        ["11:00", "0.32", "green"],
                                        ["11:30", "0.33", "green"],
                                        ["12:00", "0.34", "yellow"],
                                        ["12:30", "0.35", "yellow"],
                                        ["13:00", "0.36", "yellow"],
                                        ["13:30", "0.37", "yellow"],
                                        ["14:00", "0.38", "red"],
                                        ["14:30", "0.39", "red"],
                                        ["15:00", "0.40", "red"],
                                        ["15:30", "0.41", "red"],
                                        ["16:00", "0.40", "yellow"],
                                        ["16:30", "0.39", "yellow"],
                                        ["17:00", "0.38", "yellow"],
                                        ["17:30", "0.37", "yellow"],
                                        ["18:00", "0.36", "green"],
                                        ["18:30", "0.35", "green"],
                                        ["19:00", "0.34", "green"],
                                        ["19:30", "0.33", "green"],
                                        ["20:00", "0.32", "green"],
                                        ["20:30", "0.31", "green"],
                                        ["21:00", "0.30", "green"],
                                        ["21:30", "0.29", "green"],
                                ],
                                "barchart6": [
                                        ["10:00", "0.30", "green"],
                                        ["10:15", "0.31", "green"],
                                        ["10:30", "0.32", "green"],
                                        ["10:45", "0.33", "green"],
                                        ["11:00", "0.34", "yellow"],
                                        ["11:15", "0.35", "yellow"],
                                        ["11:30", "0.36", "yellow"],
                                        ["11:45", "0.37", "yellow"],
                                        ["12:00", "0.38", "red"],
                                        ["12:15", "0.39", "red"],
                                        ["12:30", "0.40", "red"],
                                        ["12:45", "0.41", "red"],
                                        ["13:00", "0.40", "yellow"],
                                        ["13:15", "0.39", "yellow"],
                                        ["13:30", "0.38", "yellow"],
                                        ["13:45", "0.37", "yellow"],
                                        ["14:00", "0.36", "green"],
                                        ["14:15", "0.35", "green"],
                                        ["14:30", "0.34", "green"],
                                        ["14:45", "0.33", "green"],
                                        ["15:00", "0.32", "green"],
                                        ["15:15", "0.31", "green"],
                                        ["15:30", "0.30", "green"],
                                        ["15:45", "0.29", "green"],
                                ],
                        }
                )

        def to_dict(self) -> dict[str, Any]:
                return {
                        "timestamp": self.timestamp,
                        "current_omie_price": self.current_omie_price,
                        "current_erse_color": self.current_erse_color,
                        "upcoming_sub_label": self.upcoming_sub_label,
                        "barchart24": [entry.to_raw() for entry in self.barchart24],
                        "barchart18": [entry.to_raw() for entry in self.barchart18],
                        "barchart12": [entry.to_raw() for entry in self.barchart12],
                        "barchart6": [entry.to_raw() for entry in self.barchart6],
                }

        @property
        def current_price_text(self) -> str:
                return self.current_omie_price

        @property
        def circle_color_name(self) -> str:
                return self.current_erse_color

        @property
        def next_label_text(self) -> str:
                return self.upcoming_sub_label

        @staticmethod
        def _parse_chart_field(raw_chart: Any) -> list[BarChartEntry]:
                if isinstance(raw_chart, str):
                        if raw_chart.strip() == "...":
                                return []

                        raise ValueError(
                                "String chart fields are only allowed for "
                                "'...' placeholders."
                        )

                if not isinstance(raw_chart, list):
                        raise TypeError(
                                "Chart fields must be lists or '...' placeholders."
                        )

                entries: list[BarChartEntry] = []
                for item in raw_chart:
                        if isinstance(item, str) and item.strip() == "...":
                                continue

                        entries.append(BarChartEntry.from_raw(item))

                return entries