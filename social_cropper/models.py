from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

from PyQt6.QtCore import QRectF


@dataclass
class LogoPreset:
    name: str
    svg_path: str
    size_mode: str  # 'height', 'width', or 'crop_width_percent'
    size_px: int
    margin_px: int
    size_percent: Optional[float] = None
    margin_percent: Optional[float] = None


@dataclass
class QueuedExport:
    preset_label: str
    preset: "AspectPreset"
    crop_rect: QRectF
    logo: Optional[LogoPreset]
    logo_on_right: bool
    include_logo: bool
    logo_on_bottom: bool = False
