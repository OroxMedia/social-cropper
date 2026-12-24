from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple


@dataclass(frozen=True)
class AspectPreset:
    ratio: Tuple[int, int]
    export_size: Optional[Tuple[int, int]] = None
    export_name: Optional[str] = None
    allow_logo: bool = True


ASPECT_PRESETS = {
    "Instagram Square": AspectPreset((1, 1), (1080, 1080), "IG"),
    "Instagram Portrait (4:5)": AspectPreset((4, 5), (1080, 1350), "IG"),
    "Story/Reel (9:16)": AspectPreset((9, 16), (1080, 1920), "IG"),
    "Facebook Post": AspectPreset((16, 9), (1920, 1080), "FB"),
    "X/Twitter": AspectPreset((2, 1), (1920, 960), "TWX"),
    "Ad Banner": AspectPreset((1, 1), (120, 120), "ADBANNER", allow_logo=False),
    "Wide 3:2 (Sendy wens)": AspectPreset((3, 2), (600, 400), "WENS"),
    "Ultrawide 3:1 (Sendy header)": AspectPreset((3, 1), (600, 200), "SENDY"),
}


@dataclass
class ExportOptions:
    logo_svg_path: Optional[str] = None
    logo_on_right: bool = False
    logo_on_bottom: bool = False
    logo_height_px: int = 50
    margin_px: int = 10
    include_logo: bool = True
