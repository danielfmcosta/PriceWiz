from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMainWindow, QWidget, QVBoxLayout

from views.price_window import PriceWindow

from config import APP_NAME, WINDOW_WIDTH, WINDOW_HEIGHT

class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()

        self.setStyleSheet("background-color: black;")
        self.setWindowTitle(APP_NAME)
        self.resize(WINDOW_WIDTH, WINDOW_HEIGHT)

        self._setup_ui()

    def _setup_ui(self) -> None:
        central_widget = QWidget()
        central_widget.setStyleSheet("background-color: black;")
        self.setCentralWidget(central_widget)

        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        central_widget.setLayout(layout)

        self.price_window = PriceWindow()
        layout.addStretch()
        layout.addWidget(self.price_window, alignment=Qt.AlignCenter)
        layout.addStretch()

        self.setMinimumSize(WINDOW_WIDTH, WINDOW_HEIGHT)
