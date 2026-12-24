"""Startup release checks and safe replacement for frozen Windows builds."""
from __future__ import annotations

import hashlib
import ctypes
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import traceback
from pathlib import Path
from typing import Callable

from .version import __version__
from .release_config import REPOSITORY as BUILD_REPOSITORY, SIGNER_SUBJECT

APP_NAME = "SocialCropper"
REPOSITORY = os.environ.get("SOCIAL_CROPPER_REPOSITORY", BUILD_REPOSITORY)
API_TIMEOUT = 8
DOWNLOAD_TIMEOUT = 30
MAX_RELEASE_BYTES = 500 * 1024 * 1024
UPDATE_MARKER = "--social-cropper-update-confirm"


class UpdateError(Exception):
    pass


def _process_is_running(pid: int) -> bool:
    if os.name == "nt":
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
        kernel.OpenProcess.restype = ctypes.c_void_p
        kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        kernel.WaitForSingleObject.restype = ctypes.c_ulong
        kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        kernel.CloseHandle.restype = ctypes.c_int
        handle = kernel.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
        if not handle:
            return ctypes.get_last_error() == 5  # Access denied means the process exists.
        try:
            return kernel.WaitForSingleObject(handle, 0) == 0x00000102  # WAIT_TIMEOUT
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _request(url: str, timeout: int = API_TIMEOUT):
    request = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "SocialCropper-Updater"})
    return urllib.request.urlopen(request, timeout=timeout)


def _release_asset() -> tuple[str, str, int | None] | None:
    if not REPOSITORY or "/" not in REPOSITORY:
        return None
    url = f"https://api.github.com/repos/{REPOSITORY}/releases?per_page=100"
    with _request(url) as response:
        releases = json.load(response)
    candidates = []
    for release in releases:
        if release.get("draft") or release.get("prerelease"):
            continue
        tag = release.get("tag_name", "")
        if not re.fullmatch(r"v?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", tag):
            continue
        try:
            version = tuple(int(part) for part in tag.removeprefix("v").split("."))
            current = tuple(int(part) for part in __version__.split("."))
        except ValueError:
            continue
        candidates.append((version, release))
    if not candidates:
        return None
    version, release = max(candidates, key=lambda item: item[0])
    if version <= current:
        return None
    asset = next((a for a in release.get("assets", []) if a.get("name") == f"{APP_NAME}.exe"), None)
    sums = next((a for a in release.get("assets", []) if a.get("name") == "SHA256SUMS.txt"), None)
    if not asset or not sums:
        raise UpdateError("Release is missing the executable or checksum file.")
    digest = asset.get("digest", "")
    if not digest.startswith("sha256:"):
        with _request(sums["browser_download_url"], DOWNLOAD_TIMEOUT) as response:
            text = response.read(1024 * 1024).decode("ascii")
        match = re.search(rf"^([0-9a-fA-F]{{64}})\s+\*?{re.escape(APP_NAME)}\.exe\s*$", text, re.M)
        if not match:
            raise UpdateError("Release checksum is missing or malformed.")
        digest = "sha256:" + match.group(1).lower()
    return asset["browser_download_url"], digest.removeprefix("sha256:").lower(), asset.get("size")


def _download(url: str, expected_hash: str, expected_size: int | None, callback: Callable[[int, int | None], None]) -> Path:
    folder = Path(tempfile.mkdtemp(prefix="social-cropper-update-"))
    target = folder / "SocialCropper.new.exe"
    digest = hashlib.sha256()
    count = 0
    try:
        with _request(url, DOWNLOAD_TIMEOUT) as response, target.open("wb") as output:
            length = response.headers.get("Content-Length")
            total = int(length) if length and length.isdigit() else expected_size
            if total and total > MAX_RELEASE_BYTES:
                raise UpdateError("Release executable exceeds the allowed size.")
            while True:
                chunk = response.read(256 * 1024)
                if not chunk:
                    break
                count += len(chunk)
                if count > MAX_RELEASE_BYTES:
                    raise UpdateError("Downloaded executable exceeds the allowed size.")
                output.write(chunk)
                digest.update(chunk)
                callback(count, total)
        if expected_size is not None and count != expected_size:
            raise UpdateError("Downloaded executable size does not match the release metadata.")
        if digest.hexdigest().lower() != expected_hash:
            raise UpdateError("Downloaded executable checksum verification failed.")
        if SIGNER_SUBJECT:
            _verify_signature(target)
        return target
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise


def _verify_signature(path: Path) -> None:
    script = "$s=Get-AuthenticodeSignature -LiteralPath $env:SOCIAL_CROPPER_VERIFY_PATH; if ($s.Status -ne 'Valid' -or $s.SignerCertificate.Subject -ne $env:SOCIAL_CROPPER_VERIFY_SUBJECT) { exit 1 }"
    env = _clean_environment()
    env["SOCIAL_CROPPER_VERIFY_PATH"] = str(path)
    env["SOCIAL_CROPPER_VERIFY_SUBJECT"] = SIGNER_SUBJECT
    result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script], env=env, capture_output=True, timeout=15, check=False)
    if result.returncode:
        raise UpdateError("Downloaded executable has no valid signature from the trusted publisher.")


def _clean_environment() -> dict[str, str]:
    env = os.environ.copy()
    # PyInstaller bootloader variables point at the parent's extraction folder.
    for key in ("_MEIPASS2", "_PYI_APPLICATION_HOME_DIR", "_PYI_PARENT_PROCESS_LEVEL"):
        env.pop(key, None)
    return env


def _launch_helper(download: Path, destination: Path) -> None:
    helper = download.parent / "SocialCropperUpdater.exe"
    lock = Path(tempfile.gettempdir()) / "SocialCropper-update.lock"
    owns_lock = False
    try:
        shutil.copy2(sys.executable, helper)
        for _ in range(2):
            try:
                descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                owns_lock = True
                with os.fdopen(descriptor, "w", encoding="ascii") as stream:
                    stream.write(str(os.getpid()))
                break
            except FileExistsError:
                try:
                    owner = int(lock.read_text(encoding="ascii").strip())
                    if _process_is_running(owner):
                        raise UpdateError("Another update is already running.")
                    lock.unlink(missing_ok=True)
                except ValueError:
                    lock.unlink(missing_ok=True)
        else:
            raise UpdateError("Could not acquire the update lock.")
        args = [str(helper), "--apply-update", str(os.getpid()), str(destination), str(download), str(download.parent), str(lock)]
        subprocess.Popen(args, cwd=str(destination.parent), env=_clean_environment(), close_fds=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception:
        if owns_lock:
            lock.unlink(missing_ok=True)
        shutil.rmtree(download.parent, ignore_errors=True)
        raise


def apply_update_mode(args: list[str]) -> int:
    """Private mode run by a temporary copy of the bundled executable."""
    if len(args) != 7 or args[1] != "--apply-update":
        return 2
    _, _, pid_text, destination_text, download_text, work_text, lock_text = args
    destination, download, work = Path(destination_text), Path(download_text), Path(work_text)
    lock = Path(lock_text)
    backup = destination.with_name(destination.name + ".previous")
    staged = destination.with_name(destination.name + ".update-new")
    try:
        lock.write_text(str(os.getpid()), encoding="ascii")
        # Stage on the destination volume so the final replacement remains atomic,
        # even when the user's TEMP directory is on another drive.
        shutil.copy2(download, staged)
        pid = int(pid_text)
        for _ in range(600):
            if not _process_is_running(pid):
                break
            time.sleep(0.25)
        else:
            raise UpdateError("Original application did not exit.")
        shutil.copy2(destination, backup)
        for attempt in range(30):
            try:
                if os.name == "nt":
                    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
                    kernel.MoveFileExW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_ulong]
                    kernel.MoveFileExW.restype = ctypes.c_int
                    if not kernel.MoveFileExW(str(staged), str(destination), 0x1 | 0x8):  # REPLACE_EXISTING | WRITE_THROUGH
                        raise ctypes.WinError(ctypes.get_last_error())
                else:
                    staged.replace(destination)
                break
            except OSError:
                if attempt == 29:
                    raise
                time.sleep(1)
        confirmation = work / "startup-confirmed"
        proc = subprocess.Popen([str(destination), UPDATE_MARKER, str(backup), str(work), str(confirmation)], cwd=str(destination.parent), env=_clean_environment(), close_fds=True)
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline and not confirmation.exists() and proc.poll() is None:
            time.sleep(0.25)
        if backup.exists() and not confirmation.exists():
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=10)
            destination.unlink(missing_ok=True)
            backup.replace(destination)
            subprocess.Popen([str(destination)], cwd=str(destination.parent), env=_clean_environment(), close_fds=True)
            return 1
        if confirmation.exists():
            backup.unlink(missing_ok=True)
        return 0
    except Exception:
        _log_helper_error(traceback.format_exc())
        if backup.exists():
            try:
                destination.unlink(missing_ok=True)
                backup.replace(destination)
            except OSError:
                pass
        if destination.exists():
            try:
                subprocess.Popen([str(destination)], cwd=str(destination.parent), env=_clean_environment(), close_fds=True)
            except OSError:
                pass
        return 1
    finally:
        # The running helper may still own this directory; best effort cleanup.
        if not backup.exists():
            shutil.rmtree(work, ignore_errors=True)
        staged.unlink(missing_ok=True)
        lock.unlink(missing_ok=True)


def confirm_updated_startup(args: list[str]) -> None:
    if len(args) >= 5 and args[1] == UPDATE_MARKER:
        confirmation = Path(args[4])
        try:
            confirmation.touch()
            _update_installed_version()
        except OSError:
            pass


def _update_installed_version() -> None:
    if os.name != "nt":
        return
    try:
        import winreg

        key_path = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\{F2793138-66F5-4A60-B4AB-3A7643E84EA1}_is1"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, __version__)
    except OSError:
        # Standalone builds have no installer registration to update.
        pass


def _log_helper_error(message: str) -> None:
    try:
        root = Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "SocialCropper" / "logs"
        root.mkdir(parents=True, exist_ok=True)
        with (root / "updater.log").open("a", encoding="utf-8") as log:
            log.write(f"\nUpdater helper failed:\n{message}\n")
    except OSError:
        pass

