from __future__ import annotations

import os
import re
from typing import List, Optional, Tuple

from .options import AspectPreset


RESOLUTION_PATTERN = re.compile(r"(\d{2,5})[xX](\d{2,5})")


def slugify(label: str) -> str:
    cleaned = label.strip().replace("/", "-").replace(" ", "_")
    return "".join(ch for ch in cleaned if ch.isalnum() or ch in {"_", "-"})


def clean_export_token(token: str) -> str:
    if not token:
        return ""
    cleaned = RESOLUTION_PATTERN.sub("", token)
    cleaned = re.sub(r"[_-]+", lambda m: m.group(0)[0], cleaned)
    return cleaned.strip("_-")


def normalize_segment(value: str) -> str:
    if not value:
        return ""
    value = value.replace(" ", "_")
    value = re.sub(r"[_-]{2,}", "_", value)
    return value.strip("_-")


def replace_resolution_in_name(name: str, width: int, height: int) -> Tuple[str, bool]:
    matches = list(RESOLUTION_PATTERN.finditer(name))
    if not matches:
        return name, False
    match = matches[-1]
    start, end = match.span()
    before = name[:start].rstrip("_-")
    after = name[end:].lstrip("_-")
    if before and after:
        cleaned = f"{before}_{after}"
    else:
        cleaned = before or after
    cleaned = re.sub(r"[_-]{2,}", "_", cleaned)
    cleaned = cleaned.strip("_-")
    return cleaned, True


def build_export_filename(base_name: str, token: str, width: int, height: int) -> str:
    base_clean, _ = replace_resolution_in_name(base_name, width, height)
    base_clean = normalize_segment(base_clean)
    if not base_clean:
        base_clean = normalize_segment(base_name)
    token_clean = clean_export_token(token)

    parts: List[str] = []
    if base_clean:
        parts.append(base_clean)
    if token_clean and (not base_clean or token_clean.lower() not in base_clean.lower()):
        parts.append(token_clean)
    parts.append(f"{width}x{height}")

    filename_core = "_".join(part for part in parts if part)
    if not filename_core:
        filename_core = f"export_{width}x{height}"

    return f"{filename_core}.png"


def preset_export_token(preset: AspectPreset, label: str) -> str:
    source = preset.export_name or label
    if not source:
        source = "export"
    return slugify(source)


def default_output_directory(
    current_image_path: Optional[str],
    last_open_dir: Optional[str],
) -> str:
    candidates = [
        os.path.dirname(current_image_path) if current_image_path else None,
        last_open_dir,
        os.getcwd(),
    ]
    for path in candidates:
        if path and os.path.isdir(path):
            return path
    return os.getcwd()
