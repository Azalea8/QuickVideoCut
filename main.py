import os
import sys

# Add project root to PATH so the bundled libmpv-2.dll is found.
_project_dir = os.path.dirname(os.path.abspath(__file__))
os.environ["PATH"] = _project_dir + os.pathsep + os.environ["PATH"]

from PyQt6.QtWidgets import QApplication  # noqa: E402
from main_window import MainWindow        # noqa: E402


def main():
    from logger import get as _log
    log = _log("app")
    log.info("=== QuickVideoCut starting ===")

    app = QApplication(sys.argv)
    app.setApplicationName("QuickVideoCut")
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
