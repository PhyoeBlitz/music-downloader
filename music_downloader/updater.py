"""Update the app in place: one click in the window installs a new release.

How it works, by the way the app was installed:

- zip (unpacked anywhere): download the release zip from GitHub, check it against the
  release's SHA256SUMS.txt, unpack it to a temp folder, then start a small batch script and
  quit. The script waits until the app has exited (a running exe can't be replaced), copies
  the new files over the old ones and starts the new version. Your own files in that folder
  (song lists, music) are left alone.
- Scoop / winget: the script runs `scoop update` / `winget upgrade` instead, so the package
  manager keeps track of the version.
- pip (Windows): the script runs `python -m pip install --upgrade blitz-music-downloader` with the
  same Python the app runs on.
- Run from source (python gui.py), or pip on macOS/Linux: not updated here; the app opens the
  download page.
"""

import hashlib
import os
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

from . import download_music as dm

ZIP_NAME = "MusicDownloader-windows.zip"
SUMS_NAME = "SHA256SUMS.txt"
GUI_EXE = "MusicDownloaderGUI.exe"
SCOOP_APP = "music-downloader"
PIP_NAME = "blitz-music-downloader"  # "music-downloader" was already taken on PyPI
WINGET_ID = "PhyoeBlitz.MusicDownloader"
WORK_DIR = Path(tempfile.gettempdir()) / "MusicDownloader-update"


class UpdateError(Exception):
    pass


def install_kind(exe=None, frozen=None, module_file=None, platform=None) -> str:
    """'source', 'pip', 'scoop', 'winget' or 'zip'."""
    if not (getattr(sys, "frozen", False) if frozen is None else frozen):
        parts = {p.lower() for p in Path(module_file or __file__).resolve().parts}
        if (platform or sys.platform) == "win32" and parts & {"site-packages", "dist-packages"}:
            return "pip"
        return "source"
    path = str(exe or sys.executable).replace("/", "\\").lower()
    if f"\\scoop\\apps\\{SCOOP_APP}\\" in path:
        return "scoop"
    if "\\winget\\packages\\" in path:
        return "winget"
    return "zip"


def relaunch_path(exe=None) -> Path:
    """The exe to start after updating. For Scoop, the 'current' folder, which moves to the new version."""
    exe = Path(exe or sys.executable)
    parts = list(exe.parts)
    lower = [p.lower() for p in parts]
    for i in range(len(parts) - 2):
        if lower[i] == "apps" and lower[i + 1] == SCOOP_APP:
            parts[i + 2] = "current"
            return Path(*parts)
    return exe


def asset_url(version: str, name: str) -> str:
    return f"https://github.com/{dm.REPO}/releases/download/v{version}/{name}"


def _open(url: str, timeout: float):
    req = urllib.request.Request(url, headers={"User-Agent": f"music-downloader/{dm.__version__}"})
    return urllib.request.urlopen(req, timeout=timeout)


def expected_hash(sums_text: str, name: str = ZIP_NAME) -> str:
    """The SHA-256 for `name` from a sha256sum-style file ('<hash>  <name>')."""
    for line in sums_text.splitlines():
        parts = line.strip().split()
        if len(parts) == 2 and parts[1].lstrip("*") == name and len(parts[0]) == 64:
            return parts[0].lower()
    raise UpdateError(f"{SUMS_NAME} has no checksum for {name}")


def safe_extract(zip_path: Path, dest: Path):
    """Unpack, refusing entries that would land outside `dest` ('..', absolute paths)."""
    dest = dest.resolve()
    with zipfile.ZipFile(zip_path) as z:
        for member in z.namelist():
            target = (dest / member).resolve()
            if target != dest and dest not in target.parents:
                raise UpdateError(f"unsafe path in the zip: {member}")
        z.extractall(dest)


def download_release(version: str, work: Path = WORK_DIR, progress=None, timeout: float = 30) -> Path:
    """Download and verify the release zip and unpack it. Returns the folder with the new files.

    `progress(done_bytes, total_bytes)` is called while downloading.
    """
    import shutil
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    with _open(asset_url(version, SUMS_NAME), timeout) as resp:
        want = expected_hash(resp.read().decode("utf-8", "replace"))

    zip_path, h, done = work / ZIP_NAME, hashlib.sha256(), 0
    with _open(asset_url(version, ZIP_NAME), timeout) as resp, open(zip_path, "wb") as f:
        total = int(resp.headers.get("Content-Length") or 0)
        while chunk := resp.read(1 << 16):
            f.write(chunk)
            h.update(chunk)
            done += len(chunk)
            if progress:
                progress(done, total)
    if h.hexdigest() != want:
        raise UpdateError("the download is damaged (checksum mismatch); please try again")

    files = work / "files"
    safe_extract(zip_path, files)
    if not (files / GUI_EXE).exists():
        raise UpdateError(f"{GUI_EXE} is missing from the download")
    return files


def check_writable(folder: Path):
    try:
        with tempfile.TemporaryFile(dir=folder):
            pass
    except OSError as e:
        raise UpdateError(f"can't write to {folder} ({e.strerror or e})") from e


def _q(path) -> str:
    """Quote a path for a batch file (% would otherwise be expanded)."""
    return '"' + str(path).replace("%", "%%") + '"'


def wait_pids() -> list:
    """The processes to wait for: this one, and the PyInstaller one-file launcher that started it."""
    pids = [os.getpid()]
    meipass = getattr(sys, "_MEIPASS", None)
    if getattr(sys, "frozen", False) and meipass and Path(meipass) != Path(sys.executable).parent:
        pids.append(os.getppid())
    return pids


def pip_commands(python=None):
    """(console Python for pip, the command that starts the app again) for a pip install."""
    python = Path(python or sys.executable)
    console = python.with_name("python.exe") if python.name.lower() == "pythonw.exe" else python
    windowed = python.with_name("pythonw.exe")
    if not windowed.exists():
        windowed = python
    return console, [windowed, "-m", "music_downloader.gui"]


def write_script(kind: str, pids, install_dir: Path = None, files: Path = None, relaunch=None,
                 work: Path = WORK_DIR, max_wait: int = 60, python: Path = None) -> Path:
    """The batch script that finishes the update once the app has exited.

    `relaunch` is the exe to start afterwards, or a command as a list.
    """
    # Windows' own tools by full path: a "find" from Git or MSYS earlier in PATH behaves differently.
    sys32 = "%SystemRoot%\\System32\\"
    lines = ["@echo off", f"{sys32}chcp.com 65001 >nul"]
    for i, pid in enumerate(pids):
        # `ping` as the sleep: `timeout` fails when there is no console input.
        lines += ["set /a n=0", f":wait{i}",
                  f'{sys32}tasklist.exe /FI "PID eq {pid}" /NH 2>nul | {sys32}find.exe " {pid} " >nul || goto done{i}',
                  "set /a n+=1", f"if %n% geq {max_wait} goto done{i}",
                  f"{sys32}ping.exe -n 2 127.0.0.1 >nul", f"goto wait{i}", f":done{i}"]
    if kind == "zip":
        # /E: subfolders too. /IS /IT: copy every file, even ones robocopy thinks are unchanged
        # (same size and time). No /PURGE: the user's own files in the folder stay.
        # Retries cover the moment Windows still holds the old exe after the app exits.
        lines.append(f"{sys32}robocopy.exe {_q(files)} {_q(install_dir)} /E /IS /IT /R:30 /W:1 "
                     "/NFL /NDL /NJH /NJS /NP >nul")
    elif kind == "scoop":
        lines += ["echo Updating Music Downloader with Scoop...", f"call scoop update {SCOOP_APP}"]
    elif kind == "pip":
        # The music-downloader-gui.exe launcher ends just after Python does; give it a moment.
        lines += [f"{sys32}ping.exe -n 3 127.0.0.1 >nul", "echo Updating Music Downloader with pip...",
                  f"{_q(python)} -m pip install --upgrade {PIP_NAME} || pause"]
    elif kind == "winget":
        lines += ["echo Updating Music Downloader with winget...",
                  f"winget upgrade --id {WINGET_ID} --exact --accept-source-agreements --accept-package-agreements"]
    else:
        raise ValueError(kind)
    if relaunch:
        command = relaunch if isinstance(relaunch, (list, tuple)) else [relaunch]
        lines.append('start "" ' + " ".join(_q(a) for a in command))
    work.mkdir(parents=True, exist_ok=True)
    script = work / "update.cmd"
    script.write_bytes(("\r\n".join(lines) + "\r\n").encode("utf-8"))  # exact CRLF, no BOM
    return script


def run_script(script: Path, visible: bool = False):
    """Start the script so it outlives this process."""
    flags = 0x00000200  # CREATE_NEW_PROCESS_GROUP
    flags |= 0x00000010 if visible else 0x08000000  # CREATE_NEW_CONSOLE / CREATE_NO_WINDOW
    cmd = ["cmd.exe", "/d", "/c", str(script)]
    try:  # leave any job object, so the script isn't killed together with the app
        subprocess.Popen(cmd, creationflags=flags | 0x01000000, close_fds=True, cwd=str(script.parent))
    except OSError:
        subprocess.Popen(cmd, creationflags=flags, close_fds=True, cwd=str(script.parent))


def start_update(version: str, progress=None) -> str:
    """Prepare everything and start the script. The caller must then quit the app right away.

    Returns the install kind. Raises UpdateError (or OSError) if nothing was started.
    """
    kind = install_kind()
    if kind == "source":
        raise UpdateError("running from source")
    exe = Path(sys.executable)
    if kind == "pip":
        python, relaunch = pip_commands()
        script = write_script(kind, wait_pids(), relaunch=relaunch, python=python)
    elif kind == "zip":
        check_writable(exe.parent)
        files = download_release(version, progress=progress)
        script = write_script(kind, wait_pids(), install_dir=exe.parent, files=files, relaunch=exe)
    else:
        script = write_script(kind, wait_pids(), relaunch=relaunch_path(exe))
    run_script(script, visible=kind != "zip")
    return kind


def cleanup():
    """Remove what an earlier update left in the temp folder."""
    import shutil
    shutil.rmtree(WORK_DIR, ignore_errors=True)
