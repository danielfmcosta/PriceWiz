from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
        QMainWindow,
        QWidget,
        QVBoxLayout,
        QStackedWidget,
)

from views.price_window import PriceWindow
from views.settings_window import SettingsWindow
from views.brightness_window import BrightnessWindow
from views.wifi_window import WifiWindow
from views.wifi_connect_window import WifiConnectWindow
from views.energy_profile_window import EnergyProfileWindow
from views.energy_profile_extra_window import EnergyProfileExtraWindow
from views.time_series_window import TimeSeriesWindow

from config import APP_NAME, WINDOW_WIDTH, WINDOW_HEIGHT
from services.system_actions import SystemActions


class MainWindow(QMainWindow):
        def __init__(self, system_actions: SystemActions) -> None:
                super().__init__()

                self.system_actions = system_actions

                self.setStyleSheet("background-color: black;")
                self.setWindowTitle(APP_NAME)

                self.setWindowFlags(
                        Qt.FramelessWindowHint
                )
                
                self.resize(WINDOW_WIDTH, WINDOW_HEIGHT)
                self.setMinimumSize(WINDOW_WIDTH, WINDOW_HEIGHT)

                self._setup_ui()

        def _setup_ui(self) -> None:
                central_widget = QWidget()
                central_widget.setStyleSheet("background-color: black;")
                self.setCentralWidget(central_widget)

                layout = QVBoxLayout()
                layout.setContentsMargins(0, 0, 0, 0)
                layout.setSpacing(0)
                central_widget.setLayout(layout)

                self.stack = QStackedWidget()
                self.stack.setStyleSheet("background-color: black;")

                self.price_window = PriceWindow()
                self.time_series_window = TimeSeriesWindow()
                self.settings_window = SettingsWindow(self.system_actions)
                self.brightness_window = BrightnessWindow(self.system_actions)
                self.wifi_window = WifiWindow(self.system_actions)
                self.wifi_connect_window = WifiConnectWindow(self.system_actions)
                self.energy_profile_window = EnergyProfileWindow(
                        self.system_actions
                )
                self.energy_profile_extra_window = (
                        EnergyProfileExtraWindow(self.system_actions)
                )

                self.stack.addWidget(self.price_window)
                self.stack.addWidget(self.time_series_window)
                self.stack.addWidget(self.settings_window)
                self.stack.addWidget(self.brightness_window)
                self.stack.addWidget(self.wifi_window)
                self.stack.addWidget(self.wifi_connect_window)
                self.stack.addWidget(self.energy_profile_window)
                self.stack.addWidget(self.energy_profile_extra_window)

                layout.addWidget(self.stack)