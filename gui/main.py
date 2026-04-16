import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from config import APP_NAME, FULLSCREEN
from services.gui_controller import GUIController
from views.main_window import MainWindow


def load_stylesheet(app: QApplication) -> None:
    """Load the Qt stylesheet if it exists."""
    stylesheet_path = Path(__file__).parent / "styles" / "theme.qss"

    if stylesheet_path.exists():
        app.setStyleSheet(stylesheet_path.read_text(encoding="utf-8"))


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)

    load_stylesheet(app)

    window = MainWindow()
    controller = GUIController(window.price_window)

    if FULLSCREEN:
        window.showFullScreen()
    else:
        window.show()

    exit_code = app.exec()
    controller.shutdown()
    return exit_code


if __name__ == "__main__":
    sys.exit(main())