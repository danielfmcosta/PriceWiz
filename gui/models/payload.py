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
            raise ValueError("Each bar chart entry must contain exactly 3 elements.")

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
    """Payload consumed by the GUI Price Window.

    This class models the JSON object streamed by the Calculation block to the
    GUI block.

    The GUI should not know anything about erse.data / omie.data internals.
    It should only consume the final application-state payload.
    """

    timestamp: str
    current_omie_price: str
    current_erse_color: str
    upcoming_sub_label: str
    barchart24: list[BarChartEntry]
    barchart18: list[BarChartEntry]
    barchart12: list[BarChartEntry]
    barchart6: list[BarChartEntry]
    barchart3: list[BarChartEntry]

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PriceWindowPayload":
        """Build the payload from a Python dictionary."""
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
            "barchart3",
        )

        missing = [field for field in required_fields if field not in data]
        if missing:
            raise ValueError(
                f"Missing required payload field(s): {', '.join(missing)}"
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
            barchart3=cls._parse_chart_field(data["barchart3"]),
        )

    @classmethod
    def mock(cls) -> "PriceWindowPayload":
        """Mock payload for GUI development before real socket integration."""
        return cls.from_dict(
            {
                "timestamp": "2026/04/20|10:20",
                "current_omie_price": "0.062",
                "current_erse_color": "green",
                "upcoming_sub_label": "Next Price Change: 3 hours",
                "barchart24": [
                    ["10:00", "20.79", "green"],
                    ["10:15", "21.10", "yellow"],
                    ["10:30", "25.42", "red"],
                    ["10:45", "18.90", "green"],
                ],
                "barchart18": [
                    ["10:00", "20.79", "green"],
                    ["11:00", "21.10", "yellow"],
                    ["12:00", "25.42", "red"],
                ],
                "barchart12": [
                    ["10:00", "20.79", "green"],
                    ["12:00", "21.10", "yellow"],
                    ["14:00", "25.42", "red"],
                ],
                "barchart6": [
                    ["10:00", "20.79", "green"],
                    ["14:00", "21.10", "yellow"],
                ],
                "barchart3": [
                    ["10:00", "20.79", "green"],
                ],
            }
        )

    def to_dict(self) -> dict[str, Any]:
        """Convert the payload back to a JSON-serializable dictionary."""
        return {
            "timestamp": self.timestamp,
            "current_omie_price": self.current_omie_price,
            "current_erse_color": self.current_erse_color,
            "upcoming_sub_label": self.upcoming_sub_label,
            "barchart24": [entry.to_raw() for entry in self.barchart24],
            "barchart18": [entry.to_raw() for entry in self.barchart18],
            "barchart12": [entry.to_raw() for entry in self.barchart12],
            "barchart6": [entry.to_raw() for entry in self.barchart6],
            "barchart3": [entry.to_raw() for entry in self.barchart3],
        }

    @property
    def current_price_text(self) -> str:
        """Direct GUI-facing value for the main price label."""
        return self.current_omie_price

    @property
    def circle_color_name(self) -> str:
        """Direct GUI-facing value for the circle color."""
        return self.current_erse_color

    @property
    def next_label_text(self) -> str:
        """Direct GUI-facing value for the upcoming label."""
        return self.upcoming_sub_label

    @staticmethod
    def _parse_chart_field(raw_chart: Any) -> list[BarChartEntry]:
        """Parse one barchart field from the protocol.

        During early development, the task examples show placeholders such as
        "..." for some chart fields. To keep the GUI development unblocked,
        those placeholders are accepted and interpreted as empty lists.

        In the final integrated system, these fields should ideally arrive as
        valid lists of bars already condensed by the Calculation block.
        """
        if isinstance(raw_chart, str):
            if raw_chart.strip() == "...":
                return []
            raise ValueError("String chart fields are only allowed for '...' placeholders.")

        if not isinstance(raw_chart, list):
            raise TypeError("Chart fields must be lists or '...' placeholders.")

        entries: list[BarChartEntry] = []
        for item in raw_chart:
            if isinstance(item, str) and item.strip() == "...":
                continue
            entries.append(BarChartEntry.from_raw(item))

        return entries