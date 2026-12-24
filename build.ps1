Param(
    [switch]$Clean
)

$ErrorActionPreference = 'Stop'
$gtkBin = Join-Path $PSScriptRoot "lib"
if (-not (Test-Path (Join-Path $gtkBin "cairo-2.dll"))) {
    throw "The Cairo/GTK runtime DLLs are missing from '$gtkBin'."
}
$env:PATH = "$gtkBin;$env:PATH"

if ($Clean) {
    Remove-Item -Recurse -Force -ErrorAction SilentlyContinue build
    Remove-Item -Recurse -Force -ErrorAction SilentlyContinue dist
}

$venvPython = Join-Path $PSScriptRoot ".venv-windows\Scripts\python.exe"
if (Test-Path $venvPython) {
    $pythonExe = $venvPython
} else {
    $pythonCommand = Get-Command python -ErrorAction SilentlyContinue
    if (-not $pythonCommand) {
        throw "Python was not found. Create .venv-windows or install Python and add it to PATH."
    }
    $pythonExe = $pythonCommand.Source
}

& $pythonExe -c "import PyInstaller, PyQt6, PIL, cairosvg"
if ($LASTEXITCODE -ne 0) {
    throw "The selected Python environment is missing build dependencies. Run '.venv-windows\Scripts\python.exe -m pip install -r requirements.txt' and retry."
}

$dlls = @(
    "cairo-2.dll",
    "pixman-1-0.dll",
    "libpng16.dll",
    "zlib1.dll",
    "freetype-6.dll",
    "fontconfig-1.dll",
    "harfbuzz.dll",
    "harfbuzz-subset.dll",
    "harfbuzz-gobject.dll",
    "pango-1.0-0.dll",
    "pangowin32-1.0-0.dll",
    "pangoft2-1.0-0.dll",
    "pangocairo-1.0-0.dll",
    "gobject-2.0-0.dll",
    "gmodule-2.0-0.dll",
    "gthread-2.0-0.dll",
    "glib-2.0-0.dll",
    "intl.dll",
    "iconv.dll",
    "libexpat.dll"
)

$binaryArgs = @()
foreach ($dll in $dlls) {
    $fullPath = Join-Path $gtkBin $dll
    if (-not (Test-Path $fullPath)) {
        throw "Missing DLL '$dll' in '$gtkBin'. Update build.ps1 or adjust GTK installation."
    }
    $binaryArgs += @('--add-binary', "$fullPath;.")
}

$versionInfo = Join-Path $env:TEMP 'social-cropper-version-info.txt'
& $pythonExe 'tools/make_version_info.py' $versionInfo
if ($LASTEXITCODE -ne 0) { throw "Could not generate executable version metadata." }
$dataArgs = @('--add-data', "logos;logos")

$baseArgs = @(
    'main.py',
    '--name', 'SocialCropper',
    '--onefile',
    '--windowed',
    '--noconfirm',
    '--version-file', $versionInfo
)

$pyinstallerArgs = @('-m', 'PyInstaller', '--clean') + $baseArgs + $dataArgs + $binaryArgs
& $pythonExe @pyinstallerArgs
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller failed with exit code $LASTEXITCODE."
}

Write-Host "Build complete. Output: dist/SocialCropper.exe"
