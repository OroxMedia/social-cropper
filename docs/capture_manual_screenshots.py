"""Capture reproducible screenshots of the real Social Cropper Qt interface.

Run from the repository root with .venv-linux/bin/python under an X display,
for example: xvfb-run -a .venv-linux/bin/python docs/capture_manual_screenshots.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
os.environ.setdefault("XDG_CONFIG_HOME", "/tmp/social-cropper-manual-config")
os.environ.setdefault("XDG_DATA_HOME", "/tmp/social-cropper-manual-data")

ROOT = Path(__file__).resolve().parents[1]
ASSET_DIR = ROOT / "docs" / "manual_assets"
SAMPLE_IMAGE = ASSET_DIR / "sample-landscape.png"
sys.path.insert(0, str(ROOT))

from PIL import Image, ImageDraw
from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import QApplication, QGraphicsPixmapItem

from social_cropper.main_window import MainWindow
from social_cropper.queue_dialog import ExportQueueDialog


def make_sample_image(path: Path) -> None:
    """Create a clean landscape sample for the screenshot; no external image."""
    width, height = 1800, 1920
    sy = height / 1200
    image = Image.new("RGB", (width, height))
    pixels = image.load()
    for y in range(height):
        t = y / height
        top = (60, 127, 170)
        bottom = (226, 190, 132)
        color = tuple(int(a * (1 - t) + b * t) for a, b in zip(top, bottom))
        for x in range(width):
            pixels[x, y] = color

    draw = ImageDraw.Draw(image)
    draw.ellipse((1180, 130 * sy, 1510, 460 * sy), fill=(255, 222, 155))
    scale_points = lambda pts: [(x, int(y * sy)) for x, y in pts]
    draw.polygon(scale_points([(0, 680), (280, 420), (580, 700), (900, 380), (1320, 710), (1640, 450), (1800, 590), (1800, 1200), (0, 1200)]), fill=(77, 117, 104))
    draw.polygon(scale_points([(0, 850), (420, 650), (760, 850), (1130, 610), (1450, 850), (1800, 660), (1800, 1200), (0, 1200)]), fill=(47, 94, 84))
    draw.polygon(scale_points([(0, 915), (400, 805), (780, 930), (1110, 790), (1460, 930), (1800, 800), (1800, 1200), (0, 1200)]), fill=(211, 170, 109))
    # Fine, regular highlights give the illustration a photographic texture.
    for x in range(0, width, 54):
        y = int((970 + (x % 97)) * sy)
        draw.line((x, y, x + 24, y + 2), fill=(234, 198, 139), width=3)
    image.save(path)


def capture(widget, path: Path) -> None:
    widget.repaint()
    QApplication.processEvents()
    if not widget.grab().save(str(path), "PNG"):
        raise RuntimeError(f"Could not save screenshot: {path}")


def main() -> None:
    ASSET_DIR.mkdir(parents=True, exist_ok=True)
    make_sample_image(SAMPLE_IMAGE)
    app = QApplication([])
    window = MainWindow()
    pixmap = QPixmap(str(SAMPLE_IMAGE))
    window.current_image_path = str(SAMPLE_IMAGE)
    window.original_qpixmap = pixmap
    window.scene.clear()
    window.image_item = QGraphicsPixmapItem(pixmap)
    window.scene.addItem(window.image_item)
    window.scene.setSceneRect(window.image_item.boundingRect())
    window.view.setSceneRect(window.scene.sceneRect())
    window._create_or_reset_crop_rect()
    window.resize(1280, 820)
    window.show()
    QApplication.processEvents()
    window.view.fitInView(window.scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
    window._update_queue_actions()
    QApplication.processEvents()
    capture(window, ASSET_DIR / "main-window.png")

    # Build a two-entry queue using the application's own actions and models.
    window.aspect_combo.setCurrentText("Instagram Square")
    window.queue_current_export()
    window.aspect_combo.setCurrentText("Story/Reel (9:16)")
    window.queue_current_export()
    queue_dialog = ExportQueueDialog(
        window,
        queue_provider=window.queue_manager.iter_items,
        format_entry=window.queue_manager.format_entry,
        on_edit=window.queue_manager.activate_entry,
        on_remove=window._remove_queue_entries,
        on_clear=window._clear_queue_entries,
    )
    queue_dialog.setMinimumSize(720, 340)
    queue_dialog.resize(720, 340)
    queue_dialog.show()
    QApplication.processEvents()
    capture(queue_dialog, ASSET_DIR / "queue-dialog.png")
    queue_dialog.close()

    # Capture the actual logo configuration form, then close without changing it.
    logo_path = Path(window.logo_presets[0].svg_path)

    def capture_config_and_close() -> None:
        dialog = next(
            (
                widget
                for widget in app.topLevelWidgets()
                if widget.isModal() and widget.isVisible()
            ),
            None,
        )
        if dialog is not None:
            dialog.setMinimumSize(640, 380)
            dialog.resize(640, 380)
            QApplication.processEvents()
            capture(dialog, ASSET_DIR / "logo-configuration.png")
            dialog.reject()

    QTimer.singleShot(900, capture_config_and_close)
    window._prompt_logo_config(logo_path)
    window.close()


if __name__ == "__main__":
    main()
