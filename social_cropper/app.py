from __future__ import annotations

import sys
import os
import tempfile
import traceback
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QDialog, QLabel, QProgressBar, QVBoxLayout

from .main_window import MainWindow
from .updater import UPDATE_MARKER, UpdateError, _download, _launch_helper, _release_asset, confirm_updated_startup


class StartupWindow(QDialog):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Social Cropper")
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        self.setFixedSize(330, 105)
        layout = QVBoxLayout(self)
        self.status = QLabel("Checking for updates...")
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.hide()
        layout.addWidget(self.status)
        layout.addWidget(self.progress)

    def set_status(self, message: str) -> None:
        self.status.setText(message)
        QApplication.processEvents()


def _log_update_error(error: Exception) -> None:
    try:
        root = Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "SocialCropper" / "logs"
        root.mkdir(parents=True, exist_ok=True)
        with (root / "updater.log").open("a", encoding="utf-8") as log:
            log.write(f"\n{traceback.format_exc()}\n")
    except OSError:
        pass


def main() -> None:
    app = QApplication(sys.argv)
    startup = None
    if getattr(sys, "frozen", False) and os.name == "nt" and not os.environ.get("SOCIAL_CROPPER_DISABLE_UPDATES"):
        startup = StartupWindow()
        startup.show()
        app.processEvents()
        try:
            release = _release_asset()
            if release:
                url, digest, size = release
                startup.set_status("Downloading update...")
                startup.progress.show()

                def progress(downloaded: int, total: int | None) -> None:
                    if total:
                        startup.progress.setValue(min(100, downloaded * 100 // total))
                        startup.status.setText(f"Downloading update... {downloaded / 1048576:.1f} / {total / 1048576:.1f} MB")
                    else:
                        startup.progress.setRange(0, 0)
                        startup.status.setText(f"Downloading update... {downloaded / 1048576:.1f} MB")
                    app.processEvents()

                downloaded = _download(url, digest, size, progress)
                startup.set_status("Installing update...")
                _launch_helper(downloaded, Path(sys.executable))
                app.quit()
                return
        except Exception as error:
            _log_update_error(error)
        startup.set_status("Starting application...")
    window = MainWindow()
    window.show()
    if len(sys.argv) > 1 and sys.argv[1] == UPDATE_MARKER:
        confirm_updated_startup(sys.argv)
    if startup:
        startup.close()
    sys.exit(app.exec())
