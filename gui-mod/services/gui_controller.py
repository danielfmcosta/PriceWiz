from __future__ import annotations

import json
from pathlib import Path

POSTAL_CODE_PATH = (
        Path.home()
        / ".pricewiz"
        / "postalcode.data"
)

from PySide6.QtCore import QObject, QTimer
from PySide6.QtWidgets import QMessageBox

from config import (
        SOCKET_PATH,
        SOCKET_TIMEOUT_SECONDS,
        PRICE_POLL_INTERVAL_MS,
        USE_MOCK_DATA_IF_SOCKET_FAILS,
)
from models.payload import PriceWindowPayload
from services.socket_client import SocketClient
from views.main_window import MainWindow


class GUIController(QObject):
        """Connects the GUI to data sources and user actions."""

        ENERGY_PROFILE_PATH = (
                Path(__file__).resolve().parents[1]
                / "data"
                / "user_energy_profile.json"
        )

        def __init__(self, main_window: MainWindow) -> None:
                super().__init__()

                self.main_window = main_window
                self.price_window = main_window.price_window
                self.time_series_window = main_window.time_series_window
                self.settings_window = main_window.settings_window
                self.brightness_window = main_window.brightness_window
                self.wifi_window = main_window.wifi_window
                self.wifi_connect_window = main_window.wifi_connect_window
                self.energy_profile_window = main_window.energy_profile_window
                self.energy_profile_extra_window = (
                        main_window.energy_profile_extra_window
                )

                self.current_payload: PriceWindowPayload | None = None
                self.current_forecast_range = "24h"

                self.socket_client = SocketClient(
                        socket_path=SOCKET_PATH,
                        timeout_seconds=SOCKET_TIMEOUT_SECONDS,
                )

                self.poll_timer = QTimer(self)
                self.poll_timer.setInterval(PRICE_POLL_INTERVAL_MS)
                self.poll_timer.timeout.connect(self._poll_backend_payload)

                self._connect_ui_signals()
                self._connect_socket_signals()
                self._initialize_data_source()

        def _connect_ui_signals(self) -> None:
                self.price_window.prev_button.clicked.connect(self._handle_prev)
                self.price_window.next_button.clicked.connect(self._handle_next)
                self.price_window.settings_button.clicked.connect(
                        self._handle_settings
                )
                self.time_series_window.settings_button.clicked.connect(
                        self._handle_settings
                )
                self.time_series_window.prev_button.clicked.connect(
                        self._handle_back_to_price
                )
                self.time_series_window.next_button.clicked.connect(
                        self._handle_forecast_next
                )
                self.time_series_window.range_dropdown.currentTextChanged.connect(
                        self._handle_forecast_range_changed
                )

                self.settings_window.back_button.clicked.connect(
                        self._handle_back_to_price
                )
                self.settings_window.display_button.clicked.connect(
                        self._handle_brightness
                )
                self.settings_window.wifi_button.clicked.connect(
                        self._handle_wifi
                )

                self.brightness_window.back_button.clicked.connect(
                        self._handle_back_to_settings
                )
                self.brightness_window.shutdown_button.clicked.connect(
                        self._handle_shutdown
                )

                self.wifi_window.back_button.clicked.connect(
                        self._handle_back_to_settings
                )
                self.wifi_window.refresh_button.clicked.connect(
                        self._handle_wifi_refresh
                )
                self.wifi_window.wifi_settings_button.clicked.connect(
                        self._handle_wifi_connect
                )
                self.wifi_connect_window.back_button.clicked.connect(
                        self._handle_back_to_wifi
                )
                self.settings_window.energy_profile_button.clicked.connect(
                        self._handle_energy_profile
                )
                self.energy_profile_window.back_button.clicked.connect(
                        self._handle_back_to_settings
                )
                self.energy_profile_window.submit_button.clicked.connect(
                        self._handle_energy_profile_submit
                )
                self.energy_profile_window.next_button.clicked.connect(
                        self._handle_energy_profile_next
                )
                self.energy_profile_extra_window.prev_button.clicked.connect(
                        self._handle_energy_profile_prev
                )

        def _connect_socket_signals(self) -> None:
                self.socket_client.error_occurred.connect(
                        self._handle_socket_error
                )
                self.socket_client.payload_received.connect(
                        self._handle_socket_payload
                )

        def _initialize_data_source(self) -> None:
                profile_loaded = self._load_energy_profile_from_file()

                if profile_loaded:
                        payload = (
                                self.energy_profile_window
                                .get_energy_profile_payload()
                        )

                        payload.update(
                                self.energy_profile_extra_window.get_extra_payload()
                        )

                        success = self._request_backend_payload(payload)

                        if success:
                                self._start_polling()
                        elif USE_MOCK_DATA_IF_SOCKET_FAILS:
                                self.load_mock_payload()

                        return

                self.load_mock_payload()

        def _start_polling(self) -> None:
                if not self.poll_timer.isActive():
                        self.poll_timer.start()


        def _stop_polling(self) -> None:
                if self.poll_timer.isActive():
                        self.poll_timer.stop()


        def _poll_backend_payload(self) -> None:
                payload = (
                        self.energy_profile_window
                        .get_energy_profile_payload()
                )

                payload.update(
                        self.energy_profile_extra_window.get_extra_payload()
                )

                self._request_backend_payload(payload)

        def _request_backend_payload(
                self,
                request: dict | None = None,
                use_mock_on_fail: bool = False,
        ) -> bool:
                success = self.socket_client.request_payload(request)

                if (
                        not success
                        and use_mock_on_fail
                        and USE_MOCK_DATA_IF_SOCKET_FAILS
                ):
                        self.load_mock_payload()

                return success

        def load_mock_payload(self) -> None:
                payload = PriceWindowPayload.mock()
                self.apply_payload(payload)

        def apply_payload(self, payload: PriceWindowPayload) -> None:
                self.current_payload = payload

                self.price_window.update_price_window(
                        current_omie_price=payload.current_price_text,
                        current_erse_color=payload.circle_color_name,
                        upcoming_sub_label=payload.next_label_text,
                )

                self.price_window.update_weather(
                        curr=payload.weather.curr,
                        high=payload.weather.H,
                        low=payload.weather.L,
                        icon_path=payload.weather.icon,
                )

                self.price_window.update_co2(
                        index=payload.co2.index,
                        icon_path=payload.co2.icon,
                )

                self.price_window.update_eod_cost(
                        payload.eod_cost
                )

                self.price_window.update_timestamp(payload.timestamp)

                self.time_series_window.update_timestamp(
                        payload.timestamp
                )

                self.settings_window.update_timestamp(
                        payload.timestamp
                )

                self.brightness_window.update_timestamp(
                        payload.timestamp
                )

                self.energy_profile_window.update_timestamp(
                        payload.timestamp
                )

                self.energy_profile_extra_window.update_timestamp(
                        payload.timestamp
                )

                self.wifi_window.update_timestamp(
                        payload.timestamp
                )

                self.wifi_connect_window.update_timestamp(
                        payload.timestamp
                )

                self._update_time_series_window()

        def _update_time_series_window(self) -> None:
                if self.current_payload is None:
                        return

                range_map = {
                        "6h": self.current_payload.barchart6,
                        "12h": self.current_payload.barchart12,
                        "18h": self.current_payload.barchart18,
                        "24h": self.current_payload.barchart24,
                        "48h": self.current_payload.barchart48,
                        "72h": self.current_payload.barchart72,
                }

                bars = range_map.get(
                        self.current_forecast_range,
                        self.current_payload.barchart24,
                )

                pv_map = {
                        "6h": self.current_payload.pv_prod_6,
                        "12h": self.current_payload.pv_prod_12,
                        "18h": self.current_payload.pv_prod_18,
                        "24h": self.current_payload.pv_prod_24,
                        "48h": self.current_payload.pv_prod_48,
                        "72h": self.current_payload.pv_prod_72,
                }

                pv_series = pv_map.get(
                        self.current_forecast_range,
                        self.current_payload.pv_prod_24,
                )

                consumption_map = {
                        "6h": self.current_payload.consumption_6,
                        "12h": self.current_payload.consumption_12,
                        "18h": self.current_payload.consumption_18,
                        "24h": self.current_payload.consumption_24,
                        "48h": self.current_payload.consumption_48,
                        "72h": self.current_payload.consumption_72,
                }

                consumption_series = consumption_map.get(
                        self.current_forecast_range,
                        self.current_payload.consumption_24,
                )

                self.time_series_window.update_chart(
                        bars=bars,
                        range_text=self.current_forecast_range,
                        ylim=self.current_payload.barchart_ylim,
                        pv_series=pv_series,
                        consumption_series=consumption_series,
                )

                if (
                        self.time_series_window.range_dropdown.currentText()
                        != self.current_forecast_range
                ):
                        self.time_series_window.range_dropdown.setCurrentText(
                                self.current_forecast_range
                        )

        def _handle_socket_error(self, message: str) -> None:
                print(f"Socket error: {message}")

        def _handle_socket_payload(self, raw_payload: dict) -> None:
                try:
                        payload = PriceWindowPayload.from_dict(raw_payload)
                        self.apply_payload(payload)
                except (TypeError, ValueError) as exc:
                        print(f"Invalid payload received: {exc}")

        def _handle_prev(self) -> None:
                print("PREV button clicked")

        def _handle_next(self) -> None:
                print("NEXT button clicked")

                self.main_window.stack.setCurrentWidget(
                        self.time_series_window
                )

        def _handle_forecast_next(self) -> None:
                print("FORECAST NEXT button clicked")

        def _handle_forecast_range_changed(
                self,
                selected_range: str,
        ) -> None:
                self.current_forecast_range = selected_range
                self._update_time_series_window()

        def _handle_settings(self) -> None:
                print("SETTINGS button clicked")
                self.main_window.stack.setCurrentWidget(
                        self.settings_window
                )

        def _handle_back_to_price(self) -> None:
                print("BACK TO PRICE clicked")
                self.main_window.stack.setCurrentWidget(
                        self.price_window
                )

        def _handle_brightness(self) -> None:
                print("BRIGHTNESS button clicked")
                self.main_window.stack.setCurrentWidget(
                        self.brightness_window
                )

        def _handle_wifi(self) -> None:
                print("WIFI button clicked")
                self.wifi_window.refresh_wifi_status()
                self.main_window.stack.setCurrentWidget(self.wifi_window)

        def _handle_wifi_refresh(self) -> None:
                print("WIFI REFRESH clicked")
                self.wifi_window.refresh_wifi_status()

        def _handle_wifi_connect(self) -> None:
                print("WIFI CONNECT clicked")
                self.main_window.stack.setCurrentWidget(
                        self.wifi_connect_window
                )

        def _handle_back_to_wifi(self) -> None:
                print("BACK TO WIFI clicked")
                self.wifi_connect_window.system_actions.close_keyboard()
                self.wifi_window.refresh_wifi_status()
                self.main_window.stack.setCurrentWidget(
                        self.wifi_window
                )

        def _handle_back_to_settings(self) -> None:
                print("BACK TO SETTINGS clicked")
                self.main_window.stack.setCurrentWidget(
                        self.settings_window
                )

        def _handle_energy_profile(self) -> None:
                print("ENERGY PROFILE button clicked")
                self.main_window.stack.setCurrentWidget(
                        self.energy_profile_window
                )

        def _handle_energy_profile_next(self) -> None:
                print("ENERGY PROFILE NEXT clicked")

                self.main_window.stack.setCurrentWidget(
                        self.energy_profile_extra_window
                )

        def _handle_energy_profile_prev(self) -> None:
                print("ENERGY PROFILE PREV clicked")

                self.main_window.stack.setCurrentWidget(
                        self.energy_profile_window
                )

        def _save_energy_profile_to_file(self, payload: dict) -> None:
                try:
                        self.ENERGY_PROFILE_PATH.parent.mkdir(
                                parents=True,
                                exist_ok=True,
                        )

                        with self.ENERGY_PROFILE_PATH.open(
                                "w",
                                encoding="utf-8",
                        ) as file:
                                json.dump(
                                        payload,
                                        file,
                                        indent=4,
                                        ensure_ascii=False,
                                )

                        print(
                                f"Energy profile saved to: "
                                f"{self.ENERGY_PROFILE_PATH}"
                        )

                except OSError as exc:
                        print(f"Failed to save energy profile: {exc}")

        def _save_postal_code_to_file(
                self,
                postal_code: str,
        ) -> None:
                try:
                        POSTAL_CODE_PATH.parent.mkdir(
                                parents=True,
                                exist_ok=True,
                        )

                        with POSTAL_CODE_PATH.open(
                                "w",
                                encoding="utf-8",
                        ) as file:
                                file.write(postal_code.strip())

                        print(
                                f"Postal code saved to: "
                                f"{POSTAL_CODE_PATH}"
                        )

                except OSError as exc:
                        print(
                                f"Failed to save postal code: {exc}"
                        )

        def _load_energy_profile_from_file(self) -> bool:
                if not self.ENERGY_PROFILE_PATH.exists():
                        return False

                try:
                        with self.ENERGY_PROFILE_PATH.open(
                                "r",
                                encoding="utf-8",
                        ) as file:
                                payload = json.load(file)

                        if not isinstance(payload, dict):
                                print("Saved energy profile is invalid.")
                                return False

                        self.energy_profile_window.load_energy_profile_payload(payload)
                        self.energy_profile_extra_window.load_extra_payload(payload)
                        print(
                                f"Energy profile loaded from: "
                                f"{self.ENERGY_PROFILE_PATH}"
                        )
                        return True

                except (OSError, json.JSONDecodeError) as exc:
                        print(f"Failed to load energy profile: {exc}")
                        return False

        def _handle_energy_profile_submit(self) -> None:
                print("ENERGY PROFILE SUBMIT clicked")

                payload = (
                        self.energy_profile_window
                        .get_energy_profile_payload()
                )

                payload.update(
                        self.energy_profile_extra_window.get_extra_payload()
                )

                self._save_energy_profile_to_file(payload)

                self._save_postal_code_to_file(
                        payload.get("local", "")
                )

                print("Sending payload:", payload)

                success = self._request_backend_payload(payload)

                if success:
                        self._start_polling()
                else:
                        print("Failed to send payload to calc-mod")

                self.main_window.stack.setCurrentWidget(
                        self.settings_window
                )

        def _handle_shutdown(self) -> None:
                confirm = QMessageBox.question(
                        self.brightness_window,
                        "Shut Down",
                        "Shut down the device now?",
                        QMessageBox.Yes | QMessageBox.No,
                        QMessageBox.No,
                )

                if confirm == QMessageBox.Yes:
                        self.brightness_window.system_actions.shutdown_system()

        def shutdown(self) -> None:
                self._stop_polling()