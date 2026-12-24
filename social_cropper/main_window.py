from __future__ import annotations

import io
import json
import os
import re
import shutil
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from PIL import Image
import cairosvg
from PyQt6.QtCore import Qt, QRectF, QSettings, QStandardPaths, QUrl
from PyQt6.QtGui import QAction, QPixmap, QDesktopServices
from PyQt6.QtWidgets import (
    QFileDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QToolBar,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGraphicsPixmapItem,
    QGraphicsScene,
    QLineEdit,
    QSpinBox,
    QDoubleSpinBox,
)

from .crop_rect_item import CropRectItem
from .graphics_view import GraphicsView
from .export_utils import (
    build_export_filename,
    default_output_directory,
    preset_export_token,
)
from .models import LogoPreset, QueuedExport
from .queue_dialog import ExportQueueDialog
from .queue_manager import QueueManager
from .options import ASPECT_PRESETS, AspectPreset, ExportOptions

DEFAULT_LOGO_SIZE_MODE = "crop_width_percent"
DEFAULT_LOGO_SIZE_PX = 150
DEFAULT_LOGO_MARGIN_PX = 0
DEFAULT_LOGO_PERCENT = 25.0
DEFAULT_LOGO_MARGIN_PERCENT = 1.0


try:
    RESAMPLE_METHOD = Image.Resampling.LANCZOS  # Pillow 9+
except AttributeError:  # pragma: no cover - fallback for older Pillow
    RESAMPLE_METHOD = Image.LANCZOS
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Social Cropper – Prototype")
        self.resize(1200, 800)

        self.scene = QGraphicsScene(self)
        self.view = GraphicsView(self.scene, self)
        self.setCentralWidget(self.view)

        self.image_item: Optional[QGraphicsPixmapItem] = None
        self.current_image_path: Optional[str] = None
        self.original_qpixmap: Optional[QPixmap] = None

        self.crop_item: Optional[CropRectItem] = None
        self.current_preset_label = next(iter(ASPECT_PRESETS.keys()))
        self.current_preset: AspectPreset = ASPECT_PRESETS[self.current_preset_label]

        self.export_opts = ExportOptions()
        self.logo_combo: Optional[QComboBox] = None
        self.include_logo_checkbox: Optional[QCheckBox] = None
        self.export_action: Optional[QAction] = None
        self.logo_preview_item: Optional[QGraphicsPixmapItem] = None
        self._logo_preview_pixmap: Optional[QPixmap] = None
        self._logo_warning_shown = False
        self._logo_directory = self._resolve_logo_directory()
        self._user_logo_directory = self._resolve_user_logo_directory()
        self.logo_presets: List[LogoPreset] = []
        self.current_logo_preset: Optional[LogoPreset] = None
        self._logo_include_preference = True
        self.queue_action: Optional[QAction] = None
        self.batch_action: Optional[QAction] = None
        self.view_queue_action: Optional[QAction] = None
        self._size_warning_shown_for: Set[Tuple[str, str]] = set()
        self.settings = QSettings("SocialCropper", "SocialCropperApp")
        self.last_open_dir = self.settings.value("last_open_dir", os.getcwd())
        self.queue_manager = QueueManager(self)

        self._migrate_logo_assets_once()
        self._logo_directories = self._resolve_logo_directories()

        self._init_toolbar()
        self._init_menu()
        self._load_logo_presets()

    def _init_toolbar(self):
        tb = QToolBar("Tools")
        self.addToolBar(tb)

        open_act = QAction("Open Image", self)
        open_act.triggered.connect(self.open_image)
        tb.addAction(open_act)

        tb.addWidget(QLabel("Aspect:"))
        self.aspect_combo = QComboBox()
        for label in ASPECT_PRESETS.keys():
            self.aspect_combo.addItem(label)
        self.aspect_combo.currentTextChanged.connect(self.on_aspect_changed)
        tb.addWidget(self.aspect_combo)
        self.aspect_combo.setCurrentText(self.current_preset_label)

        tb.addSeparator()

        self.include_logo_checkbox = QCheckBox("Include Logo")
        self.include_logo_checkbox.setChecked(True)
        self.include_logo_checkbox.toggled.connect(self.on_include_logo_toggled)
        tb.addWidget(self.include_logo_checkbox)

        tb.addWidget(QLabel("Logo Preset:"))
        self.logo_combo = QComboBox()
        self.logo_combo.setMinimumWidth(180)
        self.logo_combo.currentIndexChanged.connect(self.on_logo_selected)
        tb.addWidget(self.logo_combo)

        tb.addWidget(QLabel("Logo:"))
        self.logo_position_combo = QComboBox()
        self.logo_position_combo.addItem("Top-Left", (False, False))
        self.logo_position_combo.addItem("Top-Right", (True, False))
        self.logo_position_combo.addItem("Bottom-Left", (False, True))
        self.logo_position_combo.addItem("Bottom-Right", (True, True))
        self.logo_position_combo.currentIndexChanged.connect(self.on_logo_pos_changed)
        tb.addWidget(self.logo_position_combo)

        tb.addSeparator()

        self.queue_action = QAction("Add Export", self)
        self.queue_action.setEnabled(False)
        self.queue_action.triggered.connect(self.queue_current_export)
        tb.addAction(self.queue_action)

        self.view_queue_action = QAction("View Queue", self)
        self.view_queue_action.triggered.connect(self.show_queue_dialog)
        tb.addAction(self.view_queue_action)

        self.batch_action = QAction("Export Queue", self)
        self.batch_action.setEnabled(False)
        self.batch_action.triggered.connect(self.export_queue)
        tb.addAction(self.batch_action)

        tb.addSeparator()

        self.export_action = QAction("Export PNG", self)
        self.export_action.triggered.connect(self.export_png)
        tb.addAction(self.export_action)

    def _init_menu(self):
        file_menu = self.menuBar().addMenu("File")
        file_menu.addAction("Open Image", self.open_image)
        file_menu.addAction("Add Logo...", self.add_logo_preset)
        file_menu.addAction("Open Logos Folder", self.open_logos_folder)
        file_menu.addAction("Reload Logos", self.reload_logo_presets)
        file_menu.addSeparator()
        if self.queue_action is not None:
            file_menu.addAction(self.queue_action)
        if self.view_queue_action is not None:
            file_menu.addAction(self.view_queue_action)
        if self.batch_action is not None:
            file_menu.addAction(self.batch_action)
        file_menu.addSeparator()
        file_menu.addAction("Export PNG", self.export_png)
        file_menu.addSeparator()
        file_menu.addAction("Quit", self.close)

    def open_image(self):
        start_dir = self.last_open_dir if os.path.isdir(self.last_open_dir) else os.getcwd()
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Open Image",
            start_dir,
            "Images (*.png *.jpg *.jpeg *.bmp *.tif *.tiff)"
        )
        if not path:
            return
        self.last_open_dir = os.path.dirname(path)
        self.settings.setValue("last_open_dir", self.last_open_dir)
        pix = QPixmap(path)
        if pix.isNull():
            QMessageBox.critical(self, "Error", "Failed to load image.")
            return
        self.current_image_path = path
        self.original_qpixmap = pix

        self.scene.clear()
        self.crop_item = None
        self.logo_preview_item = None
        self.image_item = QGraphicsPixmapItem(pix)
        self.scene.addItem(self.image_item)
        self.scene.setSceneRect(self.image_item.boundingRect())
        self.view.setSceneRect(self.scene.sceneRect())
        self.view.fitInView(self.scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)

        self._size_warning_shown_for.clear()
        self._create_or_reset_crop_rect()
        self.queue_manager.reset_for_new_image()

    def _create_or_reset_crop_rect(self):
        if self.image_item is None:
            return
        img_rect = self.image_item.boundingRect()
        iw, ih = img_rect.width(), img_rect.height()
        arw, arh = self.current_preset.ratio
        base_w = 0.5 * min(iw, ih * arw / arh)
        base_h = base_w * arh / arw
        x = img_rect.center().x() - base_w / 2
        y = img_rect.center().y() - base_h / 2
        rect = QRectF(x, y, base_w, base_h)

        if self.crop_item is not None:
            self.scene.removeItem(self.crop_item)
            self.crop_item = None

        min_size = self._preset_min_crop_size(self.current_preset)
        self.crop_item = CropRectItem(
            rect,
            self.current_preset.ratio,
            self.image_item.boundingRect(),
            min_size=min_size,
        )
        self.scene.addItem(self.crop_item)
        self.crop_item.setZValue(10)
        self.crop_item.set_geometry_callback(self._on_crop_geometry_changed)
        self.logo_preview_item = None
        self._update_logo_preview()
        self._maybe_warn_image_too_small(self.current_preset_label, self.current_preset)
        self.queue_manager.refresh_overlays()

    def reload_logo_presets(self):
        self._load_logo_presets(show_feedback=True)

    def add_logo_preset(self) -> None:
        start_dir = self.settings.value("last_logo_dir", self.last_open_dir)
        if not start_dir or not os.path.isdir(start_dir):
            start_dir = os.getcwd()
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Add Logo (SVG)",
            start_dir,
            "SVG (*.svg)"
        )
        if not path:
            return

        self.settings.setValue("last_logo_dir", os.path.dirname(path))

        source_path = Path(path)
        if source_path.suffix.lower() != ".svg":
            QMessageBox.warning(self, "Add Logo", "Please select an SVG file.")
            return

        try:
            self._user_logo_directory.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            QMessageBox.critical(self, "Add Logo", f"Could not create logo folder: {exc}")
            return

        target_path = self._unique_logo_path(self._user_logo_directory, source_path.name)
        try:
            shutil.copy2(source_path, target_path)
        except OSError as exc:
            QMessageBox.critical(self, "Add Logo", f"Failed to copy logo: {exc}")
            return

        source_json = source_path.with_suffix(".json")
        if source_json.exists():
            target_json = target_path.with_suffix(".json")
            try:
                shutil.copy2(source_json, target_json)
            except OSError:
                pass

        self._prompt_logo_config(target_path)
        self._load_logo_presets(show_feedback=True)
        self._select_logo_by_path(str(target_path))

    def open_logos_folder(self) -> None:
        try:
            self._user_logo_directory.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            QMessageBox.critical(self, "Open Logos Folder", f"Could not open logo folder: {exc}")
            return
        url = QUrl.fromLocalFile(str(self._user_logo_directory))
        if not QDesktopServices.openUrl(url):
            QMessageBox.warning(self, "Open Logos Folder", "Failed to open the logos folder.")

    def _prompt_logo_config(self, svg_path: Path) -> None:
        config_path = svg_path.with_suffix(".json")
        config = {
            "display_name": svg_path.stem.replace("_", " "),
            "size_mode": DEFAULT_LOGO_SIZE_MODE,
            "size_px": DEFAULT_LOGO_SIZE_PX,
            "margin_px": DEFAULT_LOGO_MARGIN_PX,
            "size_percent": DEFAULT_LOGO_PERCENT,
            "margin_percent": DEFAULT_LOGO_MARGIN_PERCENT,
        }
        if config_path.exists():
            try:
                data = json.loads(config_path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    config.update(data)
            except Exception:
                pass

        dialog = QDialog(self)
        dialog.setWindowTitle("Configure Logo")
        layout = QFormLayout(dialog)

        name_input = QLineEdit(str(config.get("display_name", "")))
        layout.addRow("Display Name", name_input)

        size_mode_input = QComboBox()
        size_mode_input.addItem("Crop Width Percent", "crop_width_percent")
        size_mode_input.addItem("Width (px)", "width")
        size_mode_input.addItem("Height (px)", "height")
        current_mode = str(config.get("size_mode", DEFAULT_LOGO_SIZE_MODE)).lower()
        mode_index = size_mode_input.findData(current_mode)
        if mode_index >= 0:
            size_mode_input.setCurrentIndex(mode_index)
        layout.addRow("Size Mode", size_mode_input)

        size_px_input = QSpinBox()
        size_px_input.setRange(1, 10000)
        size_px_input.setValue(int(config.get("size_px", DEFAULT_LOGO_SIZE_PX)))
        layout.addRow("Size (px)", size_px_input)

        size_percent_input = QDoubleSpinBox()
        size_percent_input.setRange(0.1, 500.0)
        size_percent_input.setDecimals(2)
        size_percent_input.setValue(float(config.get("size_percent", DEFAULT_LOGO_PERCENT)))
        layout.addRow("Size (%)", size_percent_input)

        margin_px_input = QSpinBox()
        margin_px_input.setRange(0, 10000)
        margin_px_input.setValue(int(config.get("margin_px", DEFAULT_LOGO_MARGIN_PX)))
        layout.addRow("Margin (px)", margin_px_input)

        margin_percent_input = QDoubleSpinBox()
        margin_percent_input.setRange(0.0, 100.0)
        margin_percent_input.setDecimals(2)
        margin_percent_input.setValue(float(config.get("margin_percent", DEFAULT_LOGO_MARGIN_PERCENT)))
        layout.addRow("Margin (%)", margin_percent_input)

        def sync_fields() -> None:
            mode = size_mode_input.currentData()
            is_percent = mode == "crop_width_percent"
            size_percent_input.setEnabled(is_percent)
            margin_percent_input.setEnabled(is_percent)
            size_px_input.setEnabled(not is_percent)

        size_mode_input.currentIndexChanged.connect(sync_fields)
        sync_fields()

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addRow(buttons)

        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        config = {
            "display_name": name_input.text().strip() or svg_path.stem.replace("_", " "),
            "size_mode": size_mode_input.currentData(),
            "size_px": int(size_px_input.value()),
            "margin_px": int(margin_px_input.value()),
            "size_percent": float(size_percent_input.value()),
            "margin_percent": float(margin_percent_input.value()),
        }
        try:
            config_path.write_text(json.dumps(config, indent=2), encoding="utf-8")
        except OSError as exc:
            QMessageBox.warning(self, "Configure Logo", f"Failed to save logo settings: {exc}")

    def on_aspect_changed(self, label: str):
        self.current_preset_label = label
        self.current_preset = ASPECT_PRESETS[label]
        self._apply_logo_policy_for_current_preset()
        if self.crop_item is not None:
            min_size = self._preset_min_crop_size(self.current_preset)
            self.crop_item.set_constraints(
                self.current_preset.ratio,
                min_size=min_size,
            )
        self._update_logo_preview()
        self._maybe_warn_image_too_small(label, self.current_preset)

    def on_logo_selected(self, index: int) -> None:
        if index < 0 or self.logo_combo is None:
            self.export_opts.logo_svg_path = None
            self._logo_preview_pixmap = None
            self._update_logo_preview()
            self._update_queue_actions()
            return
        preset = self.logo_combo.itemData(index)
        if isinstance(preset, LogoPreset):
            self.current_logo_preset = preset
            self.export_opts.logo_svg_path = preset.svg_path
        else:
            self.current_logo_preset = None
            self.export_opts.logo_svg_path = None
        self._load_logo_preview_pixmap()
        self._update_logo_preview()
        self._update_queue_actions()

    def on_logo_pos_changed(self, index: int):
        on_right, on_bottom = self.logo_position_combo.itemData(index)
        self.export_opts.logo_on_right = on_right
        self.export_opts.logo_on_bottom = on_bottom
        self._update_logo_preview()

    def on_include_logo_toggled(self, checked: bool):
        if not self.current_preset.allow_logo and checked:
            checked = False
            if self.include_logo_checkbox is not None:
                self.include_logo_checkbox.blockSignals(True)
                self.include_logo_checkbox.setChecked(False)
                self.include_logo_checkbox.blockSignals(False)
        self.export_opts.include_logo = checked
        if self.current_preset.allow_logo:
            self._logo_include_preference = checked
        self._update_logo_controls_enabled()
        self._update_logo_preview()
        self._update_queue_actions()

    def export_png(self):
        include_logo = self._effective_include_logo()
        if not self._ensure_export_ready(require_logo=include_logo):
            return

        crop_rect = self.crop_item.mapRectToScene(self.crop_item.rect())
        try:
            image, (final_w, final_h) = self._generate_export_image(
                crop_rect,
                self.current_preset,
                self.current_logo_preset if include_logo else None,
                self.export_opts.logo_on_right,
                self.export_opts.logo_on_bottom,
            )
        except Exception as exc:
            QMessageBox.warning(self, "Export", str(exc))
            return

        base_name = os.path.splitext(os.path.basename(self.current_image_path))[0]
        token = preset_export_token(self.current_preset, self.current_preset_label)
        default_name = build_export_filename(base_name, token, final_w, final_h)
        default_dir = default_output_directory(self.current_image_path, self.last_open_dir)
        out_path, _ = QFileDialog.getSaveFileName(
            self,
            "Save PNG",
            os.path.join(default_dir, default_name),
            "PNG (*.png)"
        )
        if not out_path:
            return
        try:
            image.save(out_path, format="PNG")
            QMessageBox.information(self, "Export", f"Saved to: {out_path}")
        except Exception as e:
            QMessageBox.critical(self, "Export Error", str(e))

    def _rasterize_svg_to_png(
        self,
        svg_path: str,
        *,
        width_px: Optional[int] = None,
        height_px: Optional[int] = None,
    ) -> bytes:
        if width_px is not None and width_px <= 0:
            width_px = 1
        if height_px is not None and height_px <= 0:
            height_px = 1
        if width_px is None and height_px is None:
            raise ValueError("Either width_px or height_px must be provided")
        kwargs = {}
        if width_px is not None:
            kwargs["output_width"] = width_px
        if height_px is not None:
            kwargs["output_height"] = height_px
        safe_path = self._resolve_logo_path(svg_path)
        with open(safe_path, "rb") as f:
            svg_bytes = f.read()
        svg_bytes = self._sanitize_svg_bytes(svg_bytes)
        return cairosvg.svg2png(
            bytestring=svg_bytes,
            url=str(safe_path),
            **kwargs,
        )

    def _sanitize_svg_bytes(self, data: bytes) -> bytes:
        if b"<!DOCTYPE" not in data:
            return data
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            text = data.decode("utf-8", errors="ignore")

        entities: Dict[str, str] = {}

        doctype_with_subset = re.compile(
            r"<!DOCTYPE[^>]*\[(?P<subset>.*?)\][^>]*>",
            flags=re.IGNORECASE | re.DOTALL,
        )
        entity_decl = re.compile(
            r"<!ENTITY\s+([^\s]+)\s+(?:\"([^\"]*)\"|'([^']*)')\s*>",
            flags=re.IGNORECASE,
        )

        def strip_doctype(match) -> str:
            subset = match.group("subset") or ""
            for entity_match in entity_decl.finditer(subset):
                name = entity_match.group(1)
                value = entity_match.group(2) or entity_match.group(3) or ""
                entities[name] = value
            return ""

        text = doctype_with_subset.sub(strip_doctype, text)
        text = re.sub(r"<!DOCTYPE[^>]*>", "", text, flags=re.IGNORECASE)

        for name, value in entities.items():
            text = text.replace(f"&{name};", value)

        return text.encode("utf-8")

    def _resolve_logo_directory(self) -> Path:
        project_root = Path(__file__).resolve().parent.parent
        for name in ("logos", "logo"):
            candidate = project_root / name
            if candidate.exists():
                return candidate.resolve()
        return (project_root / "logos").resolve()

    def _resolve_user_logo_directory(self) -> Path:
        base = ""
        if os.name == "nt":
            base = os.environ.get("APPDATA", "")
        if not base:
            base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
        if not base:
            base = os.environ.get("XDG_DATA_HOME", "")
        if not base:
            base = str(Path.home() / ".local" / "share")
        return (Path(base) / "uitgeverijmaring" / "socialmediacropper" / "logos").resolve()

    def _resolve_logo_directories(self) -> List[Path]:
        dirs = [self._user_logo_directory]
        unique_dirs = []
        for entry in dirs:
            if entry not in unique_dirs:
                unique_dirs.append(entry)
        return unique_dirs

    def _logo_directories_label(self) -> str:
        parts = [str(path) for path in self._logo_directories]
        return ", ".join(parts)

    def _migrate_logo_assets_once(self) -> None:
        source_exists = self._logo_directory.exists()
        legacy_dirs: List[Path] = []
        legacy_base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
        if legacy_base:
            legacy_dirs.append(
                (Path(legacy_base) / "uitgeverijmaring" / "socialmediacropper" / "logos").resolve()
            )
        if os.name == "nt":
            appdata = os.environ.get("APPDATA", "")
            if appdata:
                legacy_dirs.append(
                    (Path(appdata) / "Python" / "uitgeverijmaring" / "socialmediacropper" / "logos").resolve()
                )
        source_dirs: List[Path] = []
        if source_exists:
            source_dirs.append(self._logo_directory)
        for legacy_dir in legacy_dirs:
            if legacy_dir.exists() and legacy_dir != self._user_logo_directory:
                source_dirs.append(legacy_dir)

        source_files = []
        for source_dir in source_dirs:
            source_files.extend(
                path
                for path in source_dir.glob("*")
                if path.is_file() and path.suffix.lower() in {".svg", ".json"}
            )
        target_has_files = self._user_logo_directory.exists() and any(
            path.is_file() and path.suffix.lower() in {".svg", ".json"}
            for path in self._user_logo_directory.glob("*")
        )
        already_migrated = self.settings.value("logos_migrated", False)
        if already_migrated and target_has_files and not source_files:
            return
        if not source_files:
            self.settings.setValue("logos_migrated", True)
            return
        try:
            self._user_logo_directory.mkdir(parents=True, exist_ok=True)
        except OSError:
            return
        for source_dir in source_dirs:
            for path in source_dir.glob("*"):
                if not path.is_file() or path.suffix.lower() not in {".svg", ".json"}:
                    continue
                target = self._user_logo_directory / path.name
                if target.exists():
                    continue
                try:
                    shutil.copy2(path, target)
                except OSError:
                    continue
        self.settings.setValue("logos_migrated", True)

    @staticmethod
    def _unique_logo_path(directory: Path, filename: str) -> Path:
        candidate = directory / filename
        if not candidate.exists():
            return candidate
        stem = candidate.stem
        suffix = candidate.suffix
        counter = 1
        while True:
            next_candidate = directory / f"{stem}_{counter}{suffix}"
            if not next_candidate.exists():
                return next_candidate
            counter += 1

    def _is_allowed_logo_path(self, path: Path) -> bool:
        for base in self._logo_directories:
            try:
                path.relative_to(base)
                return True
            except ValueError:
                continue
        return False

    def _maybe_warn_image_too_small(self, preset_label: str, preset: AspectPreset) -> None:
        if self.original_qpixmap is None:
            return
        if not preset.export_size:
            return

        required_w, required_h = preset.export_size
        if required_w <= 0 or required_h <= 0:
            return

        image_w = int(self.original_qpixmap.width())
        image_h = int(self.original_qpixmap.height())
        if image_w >= required_w and image_h >= required_h:
            return

        key = (self.current_image_path or "", preset_label)
        if key in self._size_warning_shown_for:
            return

        shortages = []
        if image_w < required_w:
            shortages.append(f"width {image_w}px < {required_w}px")
        if image_h < required_h:
            shortages.append(f"height {image_h}px < {required_h}px")

        detail = " and ".join(shortages)
        message = (
            f"The current image ({image_w}x{image_h}px) is smaller than the "
            f"'{preset_label}' export size ({required_w}x{required_h}px).\n\n"
            f"The {detail} will be upscaled during export, which may reduce quality."
        )
        QMessageBox.warning(self, "Image Resolution", message)
        self._size_warning_shown_for.add(key)

    @staticmethod
    def _preset_min_crop_size(
        preset: AspectPreset,
    ) -> Optional[Tuple[Optional[float], Optional[float]]]:
        if preset.export_size:
            width, height = preset.export_size
            if width > 0 and height > 0:
                return float(width), float(height)
        return None

    def _resolve_logo_path(self, svg_path: str) -> Path:
        candidate = Path(svg_path)
        if not candidate.is_absolute():
            resolved = None
            for base in self._logo_directories:
                possible = (base / candidate).resolve()
                if self._is_allowed_logo_path(possible) and possible.exists():
                    resolved = possible
                    break
            if resolved is None:
                resolved = (self._logo_directory / candidate).resolve()
            candidate = resolved
        else:
            candidate = candidate.resolve()
        if not self._is_allowed_logo_path(candidate):
            raise ValueError("Logo presets must reference files inside the logos directories.")
        if not candidate.exists() or not candidate.is_file():
            raise FileNotFoundError(f"Logo file not found: {candidate}")
        if candidate.suffix.lower() != ".svg":
            raise ValueError("Logo presets must reference SVG files.")
        return candidate

    def _logo_target_dimensions(
        self,
        logo: LogoPreset,
        final_width: float,
        final_height: float,
    ) -> Tuple[Optional[int], Optional[int]]:
        width_px: Optional[int] = None
        height_px: Optional[int] = None

        if logo.size_mode == "height":
            height_px = max(1, int(round(logo.size_px)))
        elif logo.size_mode == "width":
            width_px = max(1, int(round(logo.size_px)))
        elif logo.size_mode == "crop_width_percent":
            percent = logo.size_percent if logo.size_percent is not None else float(logo.size_px)
            if final_width > 0 and percent > 0:
                width_px = max(1, int(round(final_width * (percent / 100.0))))
        else:
            # Unknown mode, fall back to default width
            width_px = max(1, int(round(DEFAULT_LOGO_SIZE_PX)))

        if width_px is None and height_px is None:
            width_px = max(1, int(round(DEFAULT_LOGO_SIZE_PX)))

        if width_px is not None and final_width > 0:
            width_px = max(1, min(width_px, int(round(final_width))))
        if height_px is not None and final_height > 0:
            height_px = max(1, min(height_px, int(round(final_height))))

        return width_px, height_px

    def _render_logo_pixmap(
        self,
        logo: LogoPreset,
        final_width: float,
        final_height: float,
    ) -> Optional[QPixmap]:
        width_px, height_px = self._logo_target_dimensions(logo, final_width, final_height)
        try:
            logo_png = self._rasterize_svg_to_png(
                logo.svg_path,
                width_px=width_px,
                height_px=height_px,
            )
        except Exception as exc:
            QMessageBox.warning(self, "Logo", f"Failed to render logo preset: {exc}")
            return None

        pixmap = QPixmap()
        if not pixmap.loadFromData(logo_png):
            QMessageBox.warning(self, "Logo", "Could not load logo preview data.")
            return None
        return pixmap

    def _load_logo_presets(self, *, show_feedback: bool = False) -> None:
        if self.logo_combo is None:
            return

        svg_paths: List[Path] = []
        for logo_dir in self._logo_directories:
            if logo_dir.exists():
                svg_paths.extend(sorted(logo_dir.glob("*.svg")))

        self.logo_combo.blockSignals(True)
        self.logo_combo.clear()
        self.logo_presets = []
        config_errors: List[str] = []
        for path in svg_paths:
            try:
                safe_path = self._resolve_logo_path(str(path))
            except (OSError, ValueError) as exc:
                config_errors.append(f"{path.name}: {exc}")
                continue

            preset = self._build_logo_preset(safe_path)
            if preset is None:
                config_errors.append(f"{path.name}: invalid configuration; using defaults")
                preset = LogoPreset(
                    name=safe_path.stem.replace("_", " "),
                    svg_path=str(safe_path),
                    size_mode=DEFAULT_LOGO_SIZE_MODE,
                    size_px=DEFAULT_LOGO_SIZE_PX,
                    margin_px=DEFAULT_LOGO_MARGIN_PX,
                    size_percent=DEFAULT_LOGO_PERCENT,
                    margin_percent=DEFAULT_LOGO_MARGIN_PERCENT,
                )
            self.logo_presets.append(preset)
            self.logo_combo.addItem(preset.name, preset)
        self.logo_combo.blockSignals(False)

        if self.logo_presets:
            self.logo_combo.setEnabled(self.export_opts.include_logo)
            if self.include_logo_checkbox is not None:
                self.include_logo_checkbox.setEnabled(True)
            if self.logo_combo.count() > 0:
                self.logo_combo.setCurrentIndex(0)
                self.on_logo_selected(0)
            if show_feedback:
                details = "\n".join(config_errors)
                msg = (
                    "Loaded "
                    f"{len(self.logo_presets)} logo preset(s) from: "
                    f"{self._logo_directories_label()}."
                )
                if details:
                    msg += f"\n\nNotes:\n{details}"
                QMessageBox.information(
                    self,
                    "Logos Reloaded",
                    msg,
                )
        else:
            self.logo_combo.setEnabled(False)
            self.export_opts.logo_svg_path = None
            self._logo_preview_pixmap = None
            self.logo_presets = []
            self.current_logo_preset = None
            self.export_opts.include_logo = False
            if self.include_logo_checkbox is not None:
                self.include_logo_checkbox.blockSignals(True)
                self.include_logo_checkbox.setChecked(False)
                self.include_logo_checkbox.setEnabled(False)
                self.include_logo_checkbox.blockSignals(False)
            if show_feedback or not self._logo_warning_shown:
                QMessageBox.warning(
                    self,
                    "Logo Presets",
                    "No SVG logos found in the logos folders. Use 'File > Add Logo...' or reload.",
                )
                self._logo_warning_shown = True
        self._update_logo_preview()
        self._update_logo_controls_enabled()
        self._update_queue_actions()

    def _build_logo_preset(self, svg_path: Path) -> Optional[LogoPreset]:
        name = svg_path.stem.replace("_", " ")
        size_mode = DEFAULT_LOGO_SIZE_MODE
        size_px = DEFAULT_LOGO_SIZE_PX
        margin_px = DEFAULT_LOGO_MARGIN_PX
        size_percent: Optional[float] = None
        margin_percent: Optional[float] = None

        config_path = svg_path.with_suffix(".json")
        default_config = {
            "display_name": name,
            "size_mode": DEFAULT_LOGO_SIZE_MODE,
            "size_px": DEFAULT_LOGO_SIZE_PX,
            "margin_px": DEFAULT_LOGO_MARGIN_PX,
            "size_percent": DEFAULT_LOGO_PERCENT,
        }

        data = None
        if config_path.exists():
            try:
                data = json.loads(config_path.read_text(encoding="utf-8"))
            except Exception:
                data = None

        if data is None:
            # Create or repair config with defaults
            try:
                config_path.write_text(json.dumps(default_config, indent=2), encoding="utf-8")
            except Exception:
                pass
            data = default_config

        if not isinstance(data, dict):
            try:
                config_path.write_text(json.dumps(default_config, indent=2), encoding="utf-8")
            except Exception:
                pass
            data = default_config

        label = data.get("display_name") or data.get("label")
        if isinstance(label, str) and label.strip():
            name = label.strip()

        if "margin_px" in data:
            try:
                margin = int(data["margin_px"])
                if margin >= 0:
                    margin_px = margin
            except Exception:
                pass

        if "margin_percent" in data:
            try:
                mp = float(data["margin_percent"])
                if mp >= 0:
                    margin_percent = mp
            except Exception:
                pass

        if "size_mode" in data:
            mode = str(data["size_mode"]).strip().lower()
            if mode in {"height", "width"}:
                size_mode = mode
            elif mode in {"crop_width_percent", "percent_width", "percent"}:
                size_mode = "crop_width_percent"

        if "size_px" in data:
            try:
                size = int(data["size_px"])
                if size > 0:
                    size_px = size
            except Exception:
                pass

        if "height_px" in data:
            try:
                size = int(data["height_px"])
                if size > 0:
                    size_mode = "height"
                    size_px = size
            except Exception:
                pass

        if "width_px" in data:
            try:
                size = int(data["width_px"])
                if size > 0:
                    size_mode = "width"
                    size_px = size
            except Exception:
                pass

        if "size_percent" in data:
            try:
                percent = float(data["size_percent"])
                if percent > 0:
                    size_percent = percent
            except Exception:
                pass

        if "percent" in data:
            try:
                percent = float(data["percent"])
                if percent > 0:
                    size_percent = percent
            except Exception:
                pass

        if size_mode == "crop_width_percent":
            if size_percent is None:
                size_percent = DEFAULT_LOGO_PERCENT
            if margin_percent is None:
                margin_percent = DEFAULT_LOGO_MARGIN_PERCENT
        else:
            if margin_percent is None:
                margin_percent = None
        if size_px <= 0 and size_mode != "crop_width_percent":
            return None
        if size_mode not in {"height", "width"}:
            if size_mode != "crop_width_percent":
                return None
        if margin_px < 0:
            margin_px = DEFAULT_LOGO_MARGIN_PX

        return LogoPreset(
            name=name,
            svg_path=str(svg_path),
            size_mode=size_mode,
            size_px=size_px,
            margin_px=margin_px,
            size_percent=size_percent,
            margin_percent=margin_percent,
        )

    def _select_logo_by_path(self, svg_path: str) -> None:
        if self.logo_combo is None:
            return
        for idx in range(self.logo_combo.count()):
            preset = self.logo_combo.itemData(idx)
            if isinstance(preset, LogoPreset) and preset.svg_path == svg_path:
                self.logo_combo.setCurrentIndex(idx)
                return

    def _load_logo_preview_pixmap(self) -> None:
        # Reset cached pixmap; rendering happens on demand during preview updates.
        self._logo_preview_pixmap = None

    def _on_crop_geometry_changed(self, item: CropRectItem) -> None:
        self._update_logo_preview()

    def _apply_logo_policy_for_current_preset(self) -> None:
        if self.current_preset.allow_logo:
            self.export_opts.include_logo = self._logo_include_preference
        else:
            self.export_opts.include_logo = False
        if self.include_logo_checkbox is not None:
            self.include_logo_checkbox.blockSignals(True)
            self.include_logo_checkbox.setChecked(self.export_opts.include_logo)
            self.include_logo_checkbox.blockSignals(False)
        self._update_logo_controls_enabled()
        self._update_queue_actions()

    def _effective_include_logo(self) -> bool:
        return self.current_preset.allow_logo and self.export_opts.include_logo

    def _update_logo_controls_enabled(self) -> None:
        preset_allows_logo = self.current_preset.allow_logo
        include_logo = self._effective_include_logo()
        has_presets = bool(self.logo_presets)
        if self.logo_combo is not None:
            self.logo_combo.setEnabled(include_logo and has_presets)
        self.logo_position_combo.setEnabled(include_logo and has_presets)
        if self.include_logo_checkbox is not None:
            # If no presets exist, or the current preset forbids logos, disable the toggle.
            self.include_logo_checkbox.setEnabled(has_presets and preset_allows_logo)
        if not include_logo and self.logo_preview_item:
            self.logo_preview_item.setVisible(False)

    def _update_logo_preview(self) -> None:
        if not self._effective_include_logo():
            if self.logo_preview_item:
                self.logo_preview_item.setVisible(False)
            return

        if self.crop_item is None or not self.current_logo_preset:
            if self.logo_preview_item:
                self.logo_preview_item.setVisible(False)
            return

        crop_rect = self.crop_item.rect()
        if crop_rect.width() <= 0 or crop_rect.height() <= 0:
            if self.logo_preview_item:
                self.logo_preview_item.setVisible(False)
            return

        final_width = self.current_preset.export_size[0] if self.current_preset.export_size else crop_rect.width()
        final_height = self.current_preset.export_size[1] if self.current_preset.export_size else crop_rect.height()

        if final_width <= 0 or final_height <= 0:
            if self.logo_preview_item:
                self.logo_preview_item.setVisible(False)
            return

        raw_pixmap = self._render_logo_pixmap(self.current_logo_preset, final_width, final_height)
        if raw_pixmap is None:
            if self.logo_preview_item:
                self.logo_preview_item.setVisible(False)
            return

        self._logo_preview_pixmap = raw_pixmap

        crop_width = crop_rect.width()
        crop_height = crop_rect.height()
        if crop_width <= 0 or crop_height <= 0:
            if self.logo_preview_item:
                self.logo_preview_item.setVisible(False)
            return

        scene_scale_x = crop_width / final_width if final_width else 1.0
        scene_scale_y = crop_height / final_height if final_height else 1.0
        if scene_scale_x <= 0 or scene_scale_y <= 0:
            if self.logo_preview_item:
                self.logo_preview_item.setVisible(False)
            return

        scaled_width = max(1, int(round(raw_pixmap.width() * scene_scale_x)))
        scaled_height = max(1, int(round(raw_pixmap.height() * scene_scale_y)))

        pixmap = raw_pixmap.scaled(
            scaled_width,
            scaled_height,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )

        if self.logo_preview_item is None:
            self.logo_preview_item = QGraphicsPixmapItem(self.crop_item)
            self.logo_preview_item.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
            self.logo_preview_item.setZValue(20)

        self.logo_preview_item.setPixmap(pixmap)

        margin_scene_x = self.current_logo_preset.margin_px * scene_scale_x
        margin_scene_y = self.current_logo_preset.margin_px * scene_scale_y
        if self.current_logo_preset.margin_percent is not None:
            margin_scene_x += (self.current_logo_preset.margin_percent / 100.0) * crop_width
            margin_scene_y += (self.current_logo_preset.margin_percent / 100.0) * crop_height
        if self.export_opts.logo_on_right:
            x = crop_width - margin_scene_x - pixmap.width()
        else:
            x = margin_scene_x
        if self.export_opts.logo_on_bottom:
            y = crop_height - margin_scene_y - pixmap.height()
        else:
            y = margin_scene_y

        x = max(0.0, min(x, crop_width - pixmap.width()))
        y = max(0.0, min(y, crop_height - pixmap.height()))

        self.logo_preview_item.setPos(x, y)
        self.logo_preview_item.setVisible(True)

    def _remove_queue_entries(self, rows: List[int]) -> bool:
        removed = self.queue_manager.remove_entries(rows)
        if not removed:
            return False
        self.statusBar().showMessage(
            f"Removed {removed} item(s) from the export queue.",
            3000,
        )
        return True

    def _clear_queue_entries(self) -> bool:
        count = self.queue_manager.clear()
        if not count:
            return False
        self.statusBar().showMessage(
            f"Cleared {count} queued export(s).",
            3000,
        )
        return True

    def show_queue_dialog(self) -> None:
        dialog = ExportQueueDialog(
            self,
            queue_provider=self.queue_manager.iter_items,
            format_entry=self.queue_manager.format_entry,
            on_edit=self.queue_manager.activate_entry,
            on_remove=self._remove_queue_entries,
            on_clear=self._clear_queue_entries,
        )
        dialog.exec()

    def queue_current_export(self):
        include_logo = self._effective_include_logo()
        if not self._ensure_export_ready(require_logo=include_logo):
            return
        if include_logo and not self.current_logo_preset:
            QMessageBox.warning(self, "Export", "Select a logo preset before adding to the queue.")
            return

        crop_rect = self.crop_item.mapRectToScene(self.crop_item.rect())
        logo_copy = None
        if self.current_logo_preset:
            logo_copy = LogoPreset(
                name=self.current_logo_preset.name,
                svg_path=self.current_logo_preset.svg_path,
                size_mode=self.current_logo_preset.size_mode,
                size_px=self.current_logo_preset.size_px,
                margin_px=self.current_logo_preset.margin_px,
                size_percent=self.current_logo_preset.size_percent,
                margin_percent=self.current_logo_preset.margin_percent,
            )
        if include_logo and logo_copy is None:
            QMessageBox.warning(self, "Export", "Logo preset data unavailable.")
            return
        entry = QueuedExport(
            preset_label=self.current_preset_label,
            preset=self.current_preset,
            crop_rect=QRectF(crop_rect),
            logo=logo_copy,
            logo_on_right=self.export_opts.logo_on_right,
            include_logo=include_logo,
            logo_on_bottom=self.export_opts.logo_on_bottom,
        )
        action, idx = self.queue_manager.add_entry(entry)
        if action == "updated":
            self.statusBar().showMessage(
                f"Updated queued export #{idx + 1} ({self.current_preset_label}).",
                3000,
            )
        else:
            self.statusBar().showMessage(
                f"Queued export for {self.current_preset_label} ({len(self.queue_manager.items)} total).",
                3000,
            )

    def export_queue(self):
        if not self.current_image_path or self.image_item is None or self.crop_item is None:
            QMessageBox.warning(self, "Export Queue", "Open an image and set the crop first.")
            return
        if not self.queue_manager.items:
            QMessageBox.information(self, "Export Queue", "No queued exports to process.")
            return

        start_dir = default_output_directory(self.current_image_path, self.last_open_dir)
        directory = QFileDialog.getExistingDirectory(self, "Select Output Folder", start_dir)
        if not directory:
            return

        if self.queue_manager.editing_index is not None:
            self.queue_manager.set_editing_index(None)

        base_name = os.path.splitext(os.path.basename(self.current_image_path))[0]
        successes = 0
        failures = []
        remaining: List[QueuedExport] = []

        for entry in self.queue_manager.items:
            include_logo = entry.include_logo and entry.preset.allow_logo
            if include_logo and entry.logo is None:
                failures.append(f"{entry.preset_label}: missing logo preset")
                remaining.append(entry)
                continue
            logo_to_use = entry.logo if include_logo else None
            try:
                image, (final_w, final_h) = self._generate_export_image(
                    entry.crop_rect,
                    entry.preset,
                    logo_to_use,
                    entry.logo_on_right,
                    entry.logo_on_bottom,
                )
            except Exception as exc:
                failures.append(f"{entry.preset_label}: {exc}")
                remaining.append(entry)
                continue

            token = preset_export_token(entry.preset, entry.preset_label)
            filename = build_export_filename(base_name, token, final_w, final_h)
            out_path = os.path.join(directory, filename)
            try:
                image.save(out_path, format="PNG")
                successes += 1
            except Exception as exc:
                failures.append(f"{entry.preset_label}: {exc}")
                remaining.append(entry)

        self.queue_manager.items = remaining
        self._update_queue_actions()
        self.queue_manager.refresh_overlays()

        if successes:
            QMessageBox.information(
                self,
                "Export Queue",
                f"Exported {successes} image(s) to: {directory}",
            )
        if failures:
            QMessageBox.warning(
                self,
                "Export Queue",
                "Some exports failed:\n" + "\n".join(failures),
            )

    def _generate_export_image(
        self,
        crop_rect: QRectF,
        preset: AspectPreset,
        logo: Optional[LogoPreset],
        logo_on_right: bool,
        logo_on_bottom: bool = False,
    ) -> Tuple[Image.Image, Tuple[int, int]]:
        if not self.current_image_path or self.original_qpixmap is None:
            raise RuntimeError("No image loaded.")

        x = int(round(crop_rect.left()))
        y = int(round(crop_rect.top()))
        w = int(round(crop_rect.width()))
        h = int(round(crop_rect.height()))

        iw = int(self.original_qpixmap.width())
        ih = int(self.original_qpixmap.height())
        if iw <= 0 or ih <= 0:
            raise RuntimeError("Invalid image dimensions.")

        x = max(0, min(x, iw - 1))
        y = max(0, min(y, ih - 1))
        w = max(1, min(w, iw - x))
        h = max(1, min(h, ih - y))

        with Image.open(self.current_image_path) as im:
            im = im.convert("RGBA")
            cropped = im.crop((x, y, x + w, y + h))

        target_size = preset.export_size
        if target_size:
            cropped = cropped.resize(target_size, RESAMPLE_METHOD)

        if logo:
            width_px, height_px = self._logo_target_dimensions(logo, cropped.width, cropped.height)
            try:
                logo_png = self._rasterize_svg_to_png(
                    logo.svg_path,
                    width_px=width_px,
                    height_px=height_px,
                )
                logo_img = Image.open(io.BytesIO(logo_png)).convert("RGBA")
            except Exception as exc:
                raise RuntimeError(f"Failed to render logo preset: {exc}") from exc

            margin = max(0, logo.margin_px)
            if logo.margin_percent is not None:
                margin += max(0, int(round(cropped.width * (logo.margin_percent / 100.0))))
            if logo_on_right:
                lx = cropped.width - margin - logo_img.width
            else:
                lx = margin
            if logo_on_bottom:
                ly = cropped.height - margin - logo_img.height
            else:
                ly = margin

            lx = max(0, min(lx, cropped.width - logo_img.width))
            ly = max(0, min(ly, cropped.height - logo_img.height))

            cropped.alpha_composite(logo_img, (int(lx), int(ly)))

        return cropped, (cropped.width, cropped.height)

    def _ensure_export_ready(self, require_logo: bool = True) -> bool:
        if not self.current_image_path or self.image_item is None or self.crop_item is None:
            QMessageBox.warning(self, "Export", "Open an image and set the crop first.")
            return False
        if require_logo and not self.current_logo_preset:
            QMessageBox.warning(
                self,
                "Export",
                "No logo preset selected. Add a logo (File > Add Logo...) or reload logos first.",
            )
            return False
        return True

    def _update_queue_actions(self) -> None:
        if self.queue_action is not None:
            enabled = self.image_item is not None and (
                not self._effective_include_logo() or self.current_logo_preset is not None
            )
            self.queue_action.setEnabled(enabled)
            if self.queue_manager.editing_index is not None:
                self.queue_action.setText("Update Export")
            else:
                self.queue_action.setText("Add Export")
        if self.batch_action is not None:
            self.batch_action.setEnabled(bool(self.queue_manager.items))
