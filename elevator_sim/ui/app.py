"""Ponto de entrada do aplicativo desktop."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from .. import __version__, setup_logging
from .main_window import MainWindow


def main():
    setup_logging()
    app = QApplication(sys.argv)
    app.setApplicationName("Simulador de Elevadores")
    app.setApplicationVersion(__version__)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
