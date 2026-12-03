import hashlib
import io
import subprocess
import sys
import time
import zipfile

import pytest

from music_downloader import updater


@pytest.mark.parametrize("exe,frozen,expected", [
    (r"C:\Tools\MusicDownloader\MusicDownloaderGUI.exe", False, "source"),
    (r"C:\Tools\MusicDownloader\MusicDownloaderGUI.exe", True, "zip"),
    (r"C:\Users\me\scoop\apps\music-downloader\current\MusicDownloaderGUI.exe", True, "scoop"),
    (r"C:\Users\me\scoop\apps\music-downloader\2.1.1\MusicDownloaderGUI.exe", True, "scoop"),
    (r"C:\Users\me\AppData\Local\Microsoft\WinGet\Packages\PhyoeBlitz.MusicDownloader_x\MusicDownloaderGUI.exe",
     True, "winget"),
])
def test_install_kind(exe, frozen, expected):
    source = r"C:\src\music-downloader\music_downloader\updater.py"
    assert updater.install_kind(exe, frozen, module_file=source, platform="win32") == expected


def test_install_kind_pip():
    installed = r"C:\Users\me\AppData\Local\Programs\Python\Python313\Lib\site-packages\music_downloader\updater.py"
    assert updater.install_kind(frozen=False, module_file=installed, platform="win32") == "pip"
    # no batch script outside Windows: the app opens the download page instead
    assert updater.install_kind(frozen=False, module_file=installed, platform="linux") == "source"


def test_pip_commands(tmp_path):
    (tmp_path / "python.exe").write_text("")
    (tmp_path / "pythonw.exe").write_text("")
    console, relaunch = updater.pip_commands(tmp_path / "pythonw.exe")
    assert console == tmp_path / "python.exe"
    assert relaunch == [tmp_path / "pythonw.exe", "-m", "music_downloader.gui"]


def test_relaunch_path_uses_scoops_current_folder():
    exe = r"C:\Users\me\scoop\apps\music-downloader\2.1.1\MusicDownloaderGUI.exe"
    assert str(updater.relaunch_path(exe)).endswith(r"music-downloader\current\MusicDownloaderGUI.exe")
    plain = r"C:\Tools\MusicDownloaderGUI.exe"
    assert str(updater.relaunch_path(plain)) == plain


def test_expected_hash():
    h = "ab" * 32
    assert updater.expected_hash(f"{h}  MusicDownloader-windows.zip\r\n") == h
    assert updater.expected_hash(f"{h.upper()} *MusicDownloader-windows.zip") == h
    with pytest.raises(updater.UpdateError):
        updater.expected_hash(f"{h}  other.zip")


def make_zip(files: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


def test_safe_extract_refuses_paths_outside(tmp_path):
    bad = tmp_path / "bad.zip"
    bad.write_bytes(make_zip({"../evil.txt": "x"}))
    with pytest.raises(updater.UpdateError):
        updater.safe_extract(bad, tmp_path / "out")
    assert not (tmp_path / "evil.txt").exists()


class FakeResponse(io.BytesIO):
    def __init__(self, data):
        super().__init__(data)
        self.headers = {"Content-Length": str(len(data))}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def serve(monkeypatch, zip_bytes, sums_hash=None):
    sums = f"{sums_hash or hashlib.sha256(zip_bytes).hexdigest()}  MusicDownloader-windows.zip\n".encode()
    pages = {updater.asset_url("9.9.9", "SHA256SUMS.txt"): sums,
             updater.asset_url("9.9.9", "MusicDownloader-windows.zip"): zip_bytes}
    monkeypatch.setattr(updater, "_open", lambda url, timeout: FakeResponse(pages[url]))


def test_download_release_verifies_and_unpacks(tmp_path, monkeypatch):
    serve(monkeypatch, make_zip({"MusicDownloaderGUI.exe": "new gui", "README.txt": "new"}))
    seen = []
    files = updater.download_release("9.9.9", tmp_path / "work", progress=lambda d, t: seen.append((d, t)))
    assert (files / "MusicDownloaderGUI.exe").read_text() == "new gui"
    assert seen and seen[-1][0] == seen[-1][1]


def test_download_release_rejects_a_damaged_download(tmp_path, monkeypatch):
    serve(monkeypatch, make_zip({"MusicDownloaderGUI.exe": "x"}), sums_hash="0" * 64)
    with pytest.raises(updater.UpdateError, match="checksum"):
        updater.download_release("9.9.9", tmp_path / "work")


def test_scripts_for_package_managers(tmp_path):
    scoop = updater.write_script("scoop", [123], relaunch=tmp_path / "app.exe", work=tmp_path).read_text("utf-8")
    assert "scoop update music-downloader" in scoop and 'start ""' in scoop
    winget = updater.write_script("winget", [123], work=tmp_path).read_text("utf-8")
    assert "winget upgrade --id PhyoeBlitz.MusicDownloader" in winget
    pip = updater.write_script("pip", [123], python=tmp_path / "py 100%" / "python.exe", work=tmp_path,
                               relaunch=[tmp_path / "pythonw.exe", "-m", "music_downloader.gui"]).read_text("utf-8")
    python = str(tmp_path / "py 100%" / "python.exe").replace("%", "%%")
    assert f'"{python}" -m pip install --upgrade blitz-music-downloader' in pip
    assert f'start "" "{tmp_path / "pythonw.exe"}" "-m" "music_downloader.gui"' in pip


def test_check_writable(tmp_path):
    updater.check_writable(tmp_path)
    with pytest.raises(updater.UpdateError):
        updater.check_writable(tmp_path / "missing")


@pytest.mark.skipif(sys.platform != "win32", reason="the update script is a Windows batch file")
def test_zip_update_script_waits_then_replaces_files(tmp_path):
    """Run the real script: it must wait for the app to exit, then copy over it, keeping the user's files."""
    install = tmp_path / "Music Downloader 100% 音楽 ဂီတ"  # space, %, Japanese and Burmese
    install.mkdir()
    (install / "MusicDownloaderGUI.exe").write_text("old")
    (install / "my songs.csv").write_text("mine")
    files = tmp_path / "files"
    (files / "sub").mkdir(parents=True)
    (files / "MusicDownloaderGUI.exe").write_text("new")
    (files / "sub" / "x.txt").write_text("x")

    app = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(3)"])  # stands in for the app
    script = updater.write_script("zip", [app.pid], install_dir=install, files=files, work=tmp_path / "w")
    started = time.time()
    subprocess.run(["cmd.exe", "/d", "/c", str(script)], check=False, timeout=60,
                   creationflags=0x08000000)
    assert app.poll() is not None, "the script must not finish before the app has exited"
    assert time.time() - started >= 2
    assert (install / "MusicDownloaderGUI.exe").read_text() == "new"
    assert (install / "sub" / "x.txt").read_text() == "x"
    assert (install / "my songs.csv").read_text() == "mine"
