# Social Cropper

This prototype desktop app lets you crop source images into social-media aspect ratios and optionally overlay an SVG logo before exporting PNGs. It is built with PyQt6, Pillow, and CairoSVG.

## Running Locally

1. Create and activate a virtual environment (optional but recommended).
2. Install dependencies: `pip install -r requirements.txt` or `pip install pyqt6 pillow cairosvg`.
3. Launch the app: `python main.py`.

The application opens a single-window editor where you can load an image, choose an aspect preset, adjust the crop, pick a logo preset, and export the result or queue multiple exports.

## Installing and updating on Windows

Download `SocialCropper-Setup.exe` from the latest stable [GitHub Release](../../releases/latest) and run it. The installer uses a per-user folder under `%LOCALAPPDATA%`, creates a Start Menu shortcut, and offers an optional desktop shortcut. It does not need administrator access. Running a newer setup over the current installation keeps your settings and custom logos.

The installed app checks GitHub Releases when it starts. When a newer stable version is available, it downloads and verifies `SocialCropper.exe`, then replaces the installed executable and starts it. Update failures are logged to `%LOCALAPPDATA%\SocialCropper\logs\updater.log`; if an update cannot be verified or installed, the current version starts. The same update behavior applies to a standalone executable in a writable folder. Source launches do not perform executable updates.

For standalone use, download `SocialCropper.exe` from the release and put it in a writable folder. Do not keep it in a protected location such as `Program Files` if you want automatic updates.

## Building for Windows

Build on 64-bit Windows. Install the packages in `requirements.txt` into `.venv-windows`, then run `build.ps1` from PowerShell. The Cairo/GTK runtime DLLs needed by the build are stored in the repository's `lib\` folder, with available upstream license texts under `lib\licenses\`. The script uses `.venv-windows` directly and starts PyInstaller with a clean analysis. The one-file executable is written to `dist\SocialCropper.exe`.

The executable bundles Python, the application dependencies, the Cairo/GTK DLLs, and the default logo assets. PyInstaller extracts bundled files to a temporary directory when the app starts, so first launch can take longer than the previous one-folder build. `social_cropper/version.py` is the version source. CI embeds the repository automatically for update checks. To make a local test build check a public test repository, set `REPOSITORY` in `social_cropper/release_config.py` before building.

Releases are built by `.github/workflows/release.yml` after pushing a new `vMAJOR.MINOR.PATCH` tag. Use the workflow's manual dispatch to produce a test package without publishing a release; its optional `update_repository` input points the test build at a public test repository. Manual builds always use the source version. The artifacts are `SocialCropper-Setup.exe`, `SocialCropper.exe`, and `SHA256SUMS.txt`.

## Logo Assets Trust Model

- Logo presets are discovered from the per-user logos folder stored in the platform app data location. Each logo must be an SVG file and may include an optional JSON file with sizing metadata.
- The app validates that every preset resolves to an SVG that lives inside that logo directory and ignores files outside that directory or with the wrong extension.
- SVGs are rasterised with CairoSVG using the library's safe defaults (no `unsafe` mode), which prevents external resource loading and reduces the risk of a malicious SVG performing unexpected IO.
- Because the rasterisation still parses SVG markup, only place assets in the logo folder that come from sources you trust. Treat that folder similarly to other user-provided content directories under your control.

## Customising Logo Presets

For a new logo, use "File > Add Logo..." to copy an SVG into the per-user logo folder (this persists across restarts). Optionally add a JSON file with the same base name to tweak size and margin fields. Use the "Reload Logos" menu option to refresh presets while the app is running.

On the first run after this change, any existing SVG/JSON files from the project `logos/` folder are moved into the per-user logo folder.
