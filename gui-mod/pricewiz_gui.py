import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from config import APP_NAME, FULLSCREEN
from models.app_state import AppState
from services.gui_controller import GUIController
from services.system_actions import SystemActions
from views.main_window import MainWindow


def load_stylesheet(app: QApplication) -> None:
        """Load the Qt stylesheet if it exists."""
        stylesheet_path = Path(__file__).parent / "styles" / "theme.qss"

        if stylesheet_path.exists():
                app.setStyleSheet(
                        stylesheet_path.read_text(encoding="utf-8")
                )


def main() -> int:
        app = QApplication(sys.argv)
        app.setApplicationName(APP_NAME)

        load_stylesheet(app)

        app_state = AppState()
        system_actions = SystemActions(app_state)

        window = MainWindow(system_actions)
        controller = GUIController(window)

        if FULLSCREEN:
                window.setWindowFlag(Qt.FramelessWindowHint, True)
                window.showFullScreen()
        else:
                window.show()

                screen_geometry = app.primaryScreen().geometry()
                center_x = (
                        screen_geometry.width() - window.width()
                ) // 2
                center_y = (
                        screen_geometry.height() - window.height()
                ) // 2

                window.move(center_x, center_y)

        exit_code = app.exec()
        controller.shutdown()

        return exit_code


if __name__ == "__main__":
        sys.exit(main())