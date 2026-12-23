"""Release helpers: yt-dlp bump, release notes, Scoop manifest, version check, exe metadata."""
import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packaging"))
import release_tools  # noqa: E402
import update_ytdlp  # noqa: E402

from music_downloader import download_music as dm  # noqa: E402


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A copy of the files the scripts edit, so tests never touch the real repo."""
    (tmp_path / "music_downloader").mkdir()
    for name in ("requirements.txt", "pyproject.toml", "music_downloader/download_music.py", "CHANGELOG.md"):
        shutil.copy(ROOT / name, tmp_path / name)
    (tmp_path / "bucket").mkdir()
    shutil.copy(ROOT / "bucket" / "music-downloader.json", tmp_path / "bucket" / "music-downloader.json")
    monkeypatch.setattr(update_ytdlp, "ROOT", tmp_path)
    monkeypatch.setattr(release_tools, "ROOT", tmp_path)
    monkeypatch.delenv("GITHUB_OUTPUT", raising=False)
    return tmp_path


def test_bump_patch():
    assert update_ytdlp.bump_patch("2.0.0") == "2.0.1"
    assert update_ytdlp.bump_patch("2.1") == "2.1.1"


def test_no_update_changes_nothing(repo):
    req = (repo / "requirements.txt").read_text(encoding="utf-8")
    pins = {p: update_ytdlp.pinned(req, p) for p in update_ytdlp.PACKAGES}
    assert all(pins.values()), "requirements.txt must pin yt-dlp and yt-dlp-ejs with =="
    assert update_ytdlp.main(latest=pins.get) is None
    assert (repo / "requirements.txt").read_text(encoding="utf-8") == req


def test_update_bumps_pin_version_and_changelog(repo, monkeypatch):
    out = repo / "gh_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    new = update_ytdlp.main(latest=lambda p: "2099.1.1" if p == "yt-dlp" else
                            update_ytdlp.pinned((repo / "requirements.txt").read_text(encoding="utf-8"), p))
    expected = update_ytdlp.bump_patch(dm.__version__)
    assert new == expected
    assert "yt-dlp==2099.1.1" in (repo / "requirements.txt").read_text(encoding="utf-8")
    assert f'__version__ = "{expected}"' in (repo / "music_downloader" / "download_music.py").read_text(encoding="utf-8")
    pyproject = (repo / "pyproject.toml").read_text(encoding="utf-8")
    assert '"yt-dlp>=2099.1.1"' in pyproject and '"yt-dlp-ejs>=' in pyproject
    changelog = (repo / "CHANGELOG.md").read_text(encoding="utf-8")
    assert changelog.index(f"## [{expected}]") < changelog.index(f"## [{dm.__version__}]")
    assert out.read_text(encoding="utf-8") == f"new_version={expected}\n"
    # the new entry becomes the release notes of that version
    assert "2099.1.1" in release_tools.release_notes(expected)


def test_release_notes_for_current_version():
    notes = release_tools.release_notes(dm.__version__)
    section = release_tools.changelog_section(dm.__version__, (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))
    assert section, "CHANGELOG.md needs a section for the current version"
    assert notes.startswith(section)
    assert "Unblock" in notes


def test_scoop_manifest_update(repo):
    zip_path = repo / "x.zip"
    zip_path.write_bytes(b"zip bytes")
    release_tools.update_scoop("2.3.4", zip_path, repo / "bucket" / "music-downloader.json")
    data = json.loads((repo / "bucket" / "music-downloader.json").read_text(encoding="utf-8"))
    assert data["version"] == "2.3.4"
    assert data["architecture"]["64bit"]["url"].endswith("/v2.3.4/MusicDownloader-windows.zip")
    assert data["architecture"]["64bit"]["hash"] == release_tools.sha256(zip_path)
    assert data["bin"][0] == ["MusicDownloader.exe", "music-downloader"]


def test_check_version(capsys):
    release_tools.check_version(dm.__version__)
    with pytest.raises(SystemExit):
        release_tools.check_version("0.0.1")


def test_changelog_has_current_version():
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert release_tools.changelog_section(dm.__version__, text)


def test_version_info_file(tmp_path):
    import subprocess
    out = tmp_path / "v.txt"
    subprocess.run([sys.executable, str(ROOT / "packaging" / "make_version_info.py"), "2.0.0",
                    "MusicDownloader", "Music Downloader", str(out)], check=True, capture_output=True)
    text = out.read_text(encoding="utf-8")
    assert "filevers=(2, 0, 0, 0)" in text and "'ProductVersion', '2.0.0'" in text


def test_update_site_version(tmp_path):
    import datetime
    docs = tmp_path / "docs"
    shutil.copytree(ROOT / "docs", docs)
    release_tools.update_site("9.8.7", date=datetime.date(2027, 3, 5), docs=docs)
    data = json.loads((docs / "version.json").read_text(encoding="utf-8"))
    assert data == {"version": "9.8.7", "date": "2027-03-05",
                    "url": "https://github.com/PhyoeBlitz/music-downloader/releases/tag/v9.8.7"}
    html = (docs / "index.html").read_text(encoding="utf-8")
    assert html.count(">v9.8.7<") == 3  # hero, download section, zip link
    assert html.count("/releases/tag/v9.8.7") == 2
    assert "· Mar 5, 2027" in html
    assert '"softwareVersion": "9.8.7"' in html
    assert "v2.0.0" not in html
    ja = (docs / "ja" / "index.html").read_text(encoding="utf-8")
    assert ja.count(">v9.8.7<") == 3 and ja.count("/releases/tag/v9.8.7") == 2
    assert "· 2027年3月5日" in ja and '"softwareVersion": "9.8.7"' in ja


def test_site_shows_the_current_version():
    data = json.loads((ROOT / "docs" / "version.json").read_text(encoding="utf-8"))
    for page in ("index.html", "ja/index.html"):
        html = (ROOT / "docs" / page).read_text(encoding="utf-8")
        assert f">v{data['version']}<" in html and f'"softwareVersion": "{data["version"]}"' in html


def test_site_pages_link_each_other():
    en = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    ja = (ROOT / "docs" / "ja" / "index.html").read_text(encoding="utf-8")
    for html in (en, ja):
        assert 'hreflang="ja" href="https://phyoeblitz.github.io/music-downloader/ja/"' in html
        assert 'hreflang="en" href="https://phyoeblitz.github.io/music-downloader/"' in html
    assert 'href="ja/"' in en and 'href="../"' in ja
    assert 'href="site.css"' in en and 'href="../site.css"' in ja


def test_icon_files_are_committed_and_bundled():
    ico, png = ROOT / "music_downloader" / "assets" / "icon.ico", ROOT / "music_downloader" / "assets" / "icon.png"
    assert ico.read_bytes()[:4] == b"\x00\x00\x01\x00"  # ICO header
    assert png.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    build = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    assert build.count("--icon music_downloader/assets/icon.ico") == 2
    for name in ("icon.ico", "icon.png"):
        assert f'--add-data "music_downloader/assets/{name};music_downloader/assets"' in build
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert '"music_downloader.assets" = ["*.ico", "*.png"]' in pyproject


def test_update_ships_unreleased_notes(repo):
    changelog = repo / "CHANGELOG.md"
    changelog.write_text("# Changelog\n\n## [Unreleased]\n\n- A new logo.\n\n## [1.0.0] - 2026-01-01\n\n- First.\n",
                         encoding="utf-8")
    new = update_ytdlp.main(latest=lambda p: "2099.1.1")
    out = changelog.read_text(encoding="utf-8")
    assert "Unreleased" not in out
    section = release_tools.changelog_section(new, out)
    assert "A new logo." in section and "2099.1.1" in section


def test_pyproject_minimums_match_the_pins():
    """pip users get (at least) the yt-dlp the exes are built with."""
    import tomllib
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    minimums = dict(d.split(">=") for d in project["dependencies"])
    req = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    for line in req.splitlines():
        if "==" in line and not line.startswith("#"):
            name, version = line.split("==")
            assert minimums.get(name) == version, f"pyproject.toml should require {name}>={version}"
    assert project["scripts"]["music-downloader"] == "music_downloader.download_music:main"
    assert project["gui-scripts"]["music-downloader-gui"] == "music_downloader.gui:main"
    from music_downloader import updater
    assert project["name"] == updater.PIP_NAME, "the one-click update must upgrade the package PyPI knows"
