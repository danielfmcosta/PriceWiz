from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class BarChartEntry:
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
class WeatherPayload:
        curr: int
        H: int
        L: int
        icon: str

        @classmethod
        def from_dict(cls, data: Any) -> "WeatherPayload":
                if not isinstance(data, dict):
                        raise TypeError("weather must be a dictionary.")

                required_fields = ("curr", "H", "L", "icon")
                missing = [field for field in required_fields if field not in data]

                if missing:
                        raise ValueError(
                                "Missing weather field(s): "
                                f"{', '.join(missing)}"
                        )

                return cls(
                        curr=int(data["curr"]),
                        H=int(data["H"]),
                        L=int(data["L"]),
                        icon=str(data["icon"]),
                )

        def to_dict(self) -> dict[str, Any]:
                return {
                        "curr": self.curr,
                        "H": self.H,
                        "L": self.L,
                        "icon": self.icon,
                }


@dataclass(frozen=True)
class CO2Payload:
        index: int
        icon: str

        @classmethod
        def from_dict(cls, data: Any) -> "CO2Payload":
                if not isinstance(data, dict):
                        raise TypeError("co2 must be a dictionary.")

                required_fields = ("index", "icon")
                missing = [field for field in required_fields if field not in data]

                if missing:
                        raise ValueError(
                                "Missing co2 field(s): "
                                f"{', '.join(missing)}"
                        )

                return cls(
                        index=int(data["index"]),
                        icon=str(data["icon"]),
                )

        def to_dict(self) -> dict[str, Any]:
                return {
                        "index": self.index,
                        "icon": self.icon,
                }


@dataclass(frozen=True)
class PriceWindowPayload:
        timestamp: str
        current_omie_price: str
        current_erse_color: str
        upcoming_sub_label: str
        barchart_ylim: list[float]
        barchart72: list[BarChartEntry]
        barchart48: list[BarChartEntry]
        barchart24: list[BarChartEntry]
        barchart18: list[BarChartEntry]
        barchart12: list[BarChartEntry]
        barchart6: list[BarChartEntry]
        weather: WeatherPayload
        co2: CO2Payload

        @classmethod
        def from_dict(cls, data: dict[str, Any]) -> "PriceWindowPayload":
                if not isinstance(data, dict):
                        raise TypeError("Payload must be a dictionary.")

                required_fields = (
                        "timestamp",
                        "current_omie_price",
                        "current_erse_color",
                        "upcoming_sub_label",
                        "barchart_ylim",
                        "barchart72",
                        "barchart48",
                        "barchart24",
                        "barchart18",
                        "barchart12",
                        "barchart6",
                        "weather",
                        "co2",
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
                        barchart_ylim=cls._parse_ylim(data["barchart_ylim"]),
                        barchart72=cls._parse_chart_field(data["barchart72"]),
                        barchart48=cls._parse_chart_field(data["barchart48"]),
                        barchart24=cls._parse_chart_field(data["barchart24"]),
                        barchart18=cls._parse_chart_field(data["barchart18"]),
                        barchart12=cls._parse_chart_field(data["barchart12"]),
                        barchart6=cls._parse_chart_field(data["barchart6"]),
                        weather=WeatherPayload.from_dict(data["weather"]),
                        co2=CO2Payload.from_dict(data["co2"]),
                )

        def to_dict(self) -> dict[str, Any]:
                return {
                        "timestamp": self.timestamp,
                        "current_omie_price": self.current_omie_price,
                        "current_erse_color": self.current_erse_color,
                        "upcoming_sub_label": self.upcoming_sub_label,
                        "barchart_ylim": self.barchart_ylim,
                        "barchart72": [entry.to_raw() for entry in self.barchart72],
                        "barchart48": [entry.to_raw() for entry in self.barchart48],
                        "barchart24": [entry.to_raw() for entry in self.barchart24],
                        "barchart18": [entry.to_raw() for entry in self.barchart18],
                        "barchart12": [entry.to_raw() for entry in self.barchart12],
                        "barchart6": [entry.to_raw() for entry in self.barchart6],
                        "weather": self.weather.to_dict(),
                        "co2": self.co2.to_dict(),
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
        def _parse_ylim(raw_ylim: Any) -> list[float]:
                if not isinstance(raw_ylim, list):
                        raise TypeError("barchart_ylim must be a list.")

                if len(raw_ylim) != 2:
                        raise ValueError(
                                "barchart_ylim must contain exactly 2 values."
                        )

                return [float(raw_ylim[0]), float(raw_ylim[1])]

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

        @classmethod
        def mock(cls) -> "PriceWindowPayload":
                return cls.from_dict(
                        {
                                "timestamp": "2026/04/20|10:20",
                                "current_omie_price": "0.062",
                                "current_erse_color": "green",
                                "upcoming_sub_label": "Next price increase at 18:45",
                                "barchart_ylim": [0.000, 0.410],
                                "barchart72": cls._mock_chart(),
                                "barchart48": cls._mock_chart(),
                                "barchart24": cls._mock_chart(),
                                "barchart18": cls._mock_chart(),
                                "barchart12": cls._mock_chart(),
                                "barchart6": cls._mock_chart(),
                                "weather": {
                                        "curr": 35,
                                        "H": 37,
                                        "L": 32,
                                        "icon": "",
                                },
                                "co2": {
                                        "index": 170,
                                        "icon": "",
                                },
                        }
                )

        @staticmethod
        def _mock_chart() -> list[list[str]]:
                return [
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
                ]