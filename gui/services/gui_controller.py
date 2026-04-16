from __future__ import annotations

from PySide6.QtCore import QObject

from models.payload import PriceWindowPayload
from views.price_window import PriceWindow


class GUIController(QObject):
    """Connects GUI widgets with application data.

    For now, this controller uses mock payload data so the GUI can be developed
    independently from the real UNIX socket integration.

    Later, the mock-loading path can be replaced by data received from the
    Calculation block through socket_client.py.
    """

    def __init__(self, price_window: PriceWindow) -> None:
        super().__init__()
        self.price_window = price_window
        self.current_payload: PriceWindowPayload | None = None

        self._connect_signals()
        self.load_mock_payload()

    def _connect_signals(self) -> None:
        """Connect button actions from the PriceWindow."""
        self.price_window.prev_button.clicked.connect(self._handle_prev)
        self.price_window.next_button.clicked.connect(self._handle_next)
        self.price_window.settings_button.clicked.connect(self._handle_settings)

    def load_mock_payload(self) -> None:
        """Load mock data into the GUI.

        This keeps the GUI testable before the real socket protocol is ready.
        """
        payload = PriceWindowPayload.mock()
        self.apply_payload(payload)

    def apply_payload(self, payload: PriceWindowPayload) -> None:
        """Apply a payload to the PriceWindow."""
        self.current_payload = payload

        self.price_window.update_price_window(
            current_omie_price=payload.current_price_text,
            current_erse_color=payload.circle_color_name,
            upcoming_sub_label=payload.next_label_text,
        )

    def _handle_prev(self) -> None:
        """Handle PREV button click.

        For now this is just a placeholder for future navigation or chart-scale
        switching logic.
        """
        print("PREV button clicked")

    def _handle_next(self) -> None:
        """Handle NEXT button click.

        For now this is just a placeholder for future navigation or chart-scale
        switching logic.
        """
        print("NEXT button clicked")

    def _handle_settings(self) -> None:
        """Handle settings button click.

        Later this can open a settings window or trigger a system-level action.
        """
        print("SETTINGS button clicked")