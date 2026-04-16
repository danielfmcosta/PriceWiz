from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMainWindow, QWidget, QVBoxLayout

from views.price_window import PriceWindow


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()

        self.setStyleSheet("background-color: black;")
        self.setWindowTitle("PriceWiz")
        self.resize(320, 240)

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

        self.setMinimumSize(320, 240)

class ScaledWidget(QWidget):
    def __init__(self, child: QWidget):
        super().__init__()
        self.child = child
        self.child.setParent(self)

    def resizeEvent(self, event):
        w = self.width()
        h = self.height()

        base_w = self.child.base_width
        base_h = self.child.base_height

        scale = min(w / base_w, h / base_h)

        new_w = base_w * scale
        new_h = base_h * scale

        x = (w - new_w) / 2
        y = (h - new_h) / 2

        self.child.setGeometry(int(x), int(y), int(new_w), int(new_h))