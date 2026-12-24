from __future__ import annotations

from typing import Iterable, List, Optional, TYPE_CHECKING

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QBrush, QColor, QPen

from .models import LogoPreset, QueuedExport
from .queue_overlay_item import QueueOverlayItem

if TYPE_CHECKING:  # pragma: no cover
    from .main_window import MainWindow


class QueueManager:
    def __init__(self, window: "MainWindow") -> None:
        self.window = window
        self.items: List[QueuedExport] = []
        self.overlay_items: List[QueueOverlayItem] = []
        self.editing_index: Optional[int] = None

    # --- Basic access helpers -------------------------------------------------

    def iter_items(self) -> Iterable[QueuedExport]:
        return tuple(self.items)

    def format_entry(self, index: int, entry: QueuedExport) -> str:
        crop_w = int(round(entry.crop_rect.width()))
        crop_h = int(round(entry.crop_rect.height()))
        preset_size = ""
        if entry.preset.export_size:
            target_w, target_h = entry.preset.export_size
            preset_size = f" -> {target_w}x{target_h}"
        include_logo = entry.include_logo and entry.preset.allow_logo
        if include_logo:
            logo_name = entry.logo.name if entry.logo else "Missing"
            if entry.logo_on_bottom:
                position = "Bottom-Right" if entry.logo_on_right else "Bottom-Left"
            else:
                position = "Top-Right" if entry.logo_on_right else "Top-Left"
            logo_part = f"Logo: {logo_name} ({position})"
        else:
            logo_part = "Logo: None"
        return (
            f"{index + 1}. {entry.preset_label}{preset_size} | "
            f"Crop {crop_w}x{crop_h} | {logo_part}"
        )

    # --- State lifecycle ------------------------------------------------------

    def reset_for_new_image(self) -> None:
        self.items.clear()
        self.editing_index = None
        self.window._update_queue_actions()
        self.refresh_overlays()

    # --- Overlay handling -----------------------------------------------------

    def refresh_overlays(self) -> None:
        scene = self.window.scene
        crop_item = self.window.crop_item

        for item in self.overlay_items:
            if item.scene() is scene:
                scene.removeItem(item)
        self.overlay_items.clear()

        if crop_item is not None:
            crop_item.set_snap_targets(tuple())

        if self.window.image_item is None or not self.items:
            return

        snap_rects: List[QRectF] = []

        for idx, entry in enumerate(self.items):
            rect = entry.crop_rect
            if rect.width() <= 0 or rect.height() <= 0:
                continue
            if self.editing_index is not None and idx == self.editing_index:
                continue
            overlay = QueueOverlayItem(
                QRectF(0, 0, rect.width(), rect.height()),
                idx,
                self.activate_entry,
            )
            overlay.setPos(rect.topLeft())
            overlay.setBrush(QBrush(Qt.BrushStyle.NoBrush))
            overlay.setPen(QPen(QColor(255, 255, 255, 230), 2, Qt.PenStyle.DashLine))
            overlay.setZValue(5)
            scene.addItem(overlay)
            self.overlay_items.append(overlay)
            snap_rects.append(QRectF(rect))

        if crop_item is not None:
            crop_item.set_snap_targets(tuple(snap_rects))

    # --- Editing helpers ------------------------------------------------------

    def add_entry(self, entry: QueuedExport) -> tuple[str, int]:
        if self.editing_index is not None and 0 <= self.editing_index < len(self.items):
            idx = self.editing_index
            self.items[idx] = entry
            self.set_editing_index(None)
            action = "updated"
        else:
            self.items.append(entry)
            self.window._update_queue_actions()
            self.refresh_overlays()
            action = "added"
            idx = len(self.items) - 1
        return action, idx

    def remove_entries(self, rows: List[int]) -> int:
        removed = 0
        for row in sorted(rows, reverse=True):
            if 0 <= row < len(self.items):
                del self.items[row]
                removed += 1
        if not removed:
            return 0
        if self.editing_index is not None:
            self.set_editing_index(None)
        else:
            self.window._update_queue_actions()
            self.refresh_overlays()
        return removed

    def clear(self) -> int:
        if not self.items:
            return 0
        count = len(self.items)
        self.items.clear()
        if self.editing_index is not None:
            self.set_editing_index(None)
        else:
            self.window._update_queue_actions()
            self.refresh_overlays()
        return count

    def activate_entry(self, index: int) -> None:
        if not (0 <= index < len(self.items)):
            return
        entry = self.items[index]
        crop_item = self.window.crop_item
        if crop_item is None:
            return

        self.set_editing_index(index)

        if self.window.aspect_combo.currentText() != entry.preset_label:
            self.window.aspect_combo.setCurrentText(entry.preset_label)
        else:
            self.window.current_preset_label = entry.preset_label
            self.window.current_preset = entry.preset

        include_logo = entry.include_logo and entry.preset.allow_logo
        self.window.export_opts.include_logo = include_logo
        if entry.preset.allow_logo:
            self.window._logo_include_preference = include_logo
        if self.window.include_logo_checkbox is not None:
            self.window.include_logo_checkbox.blockSignals(True)
            self.window.include_logo_checkbox.setChecked(include_logo)
            self.window.include_logo_checkbox.blockSignals(False)
        self.window._update_logo_controls_enabled()

        crop_item.load_scene_rect(entry.crop_rect)
        self._select_logo(entry.logo)

        self.window.export_opts.logo_on_right = entry.logo_on_right
        self.window.export_opts.logo_on_bottom = entry.logo_on_bottom
        position = (entry.logo_on_right, entry.logo_on_bottom)
        position_index = self.window.logo_position_combo.findData(position)
        if position_index >= 0:
            self.window.logo_position_combo.setCurrentIndex(position_index)
        self.window._update_queue_actions()

        self.window.statusBar().showMessage(
            f"Editing queued export #{index + 1}: {entry.preset_label}",
            3000,
        )

    def _select_logo(self, logo: Optional[LogoPreset]) -> None:
        combo = self.window.logo_combo
        if combo is None:
            return
        if logo is None:
            if combo.currentIndex() != -1:
                combo.setCurrentIndex(-1)
            return
        for idx, preset in enumerate(self.window.logo_presets):
            if preset.svg_path == logo.svg_path:
                if combo.currentIndex() != idx:
                    combo.setCurrentIndex(idx)
                else:
                    self.window.current_logo_preset = preset
                    self.window.export_opts.logo_svg_path = preset.svg_path
                    self.window._update_logo_preview()
                return
        if combo.currentIndex() != -1:
            combo.setCurrentIndex(-1)
        self.window.statusBar().showMessage(
            "Logo preset for this queued export is unavailable.",
            3000,
        )

    def set_editing_index(self, index: Optional[int]) -> None:
        if index == self.editing_index:
            return
        self.editing_index = index
        self.window._update_queue_actions()
        self.refresh_overlays()
