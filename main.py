#!/usr/bin/env python3
"""Entry point for the Social Cropper prototype."""

import os
import sys
from pathlib import Path

if len(sys.argv) > 1 and sys.argv[1] == "--apply-update":
    from social_cropper.updater import apply_update_mode
    raise SystemExit(apply_update_mode(sys.argv))

# --- Ensure Cairo DLLs are found (for both dev and PyInstaller builds) ---
if getattr(sys, "frozen", False):
    # Running inside a PyInstaller bundle
    dll_path = sys._MEIPASS
else:
    # Running from source
    local_lib = Path(__file__).resolve().parent / "lib"
    dll_path = str(local_lib if local_lib.exists() else Path(r"C:\gtk\bin"))

# Register the directory containing cairo*.dll, etc.
if os.name == "nt" and Path(dll_path).is_dir():
    os.add_dll_directory(dll_path)

# --- Import after DLL path is registered ---
from social_cropper import main


if __name__ == "__main__":
    main()
