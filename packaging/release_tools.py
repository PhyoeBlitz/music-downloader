"""Small release helpers used by .github/workflows/release.yml.

  python packaging/release_tools.py notes <version>          release notes from CHANGELOG.md
  python packaging/release_tools.py scoop <version> <zip>    update bucket/music-downloader.json
  python packaging/release_tools.py check-version <version>  fail unless download_music.__version__ matches
  python packaging/release_tools.py site <version>           show the version on the landing page (docs/)
  python packaging/release_tools.py notices <out-file>       licenses of everything bundled into the exes
"""

import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCOOP_MANIFEST = ROOT / "bucket" / "music-downloader.json"
ZIP_URL = "https://github.com/PhyoeBlitz/music-downloader/releases/download/v{version}/MusicDownloader-windows.zip"
BUNDLED = ["yt-dlp", "yt-dlp-ejs", "tkinterdnd2", "pyinstaller"]
RULE = "=" * 72

FOOTER = """
---

**Download:** `MusicDownloader-windows.zip` below (app + command line). FFmpeg is required, see README.txt inside.
Or install with `winget install PhyoeBlitz.MusicDownloader` / Scoop / `pip install blitz-music-downloader` (see the README).

The exes aren't code-signed. To avoid the "Windows protected your PC" warning, right-click the zip,
choose Properties, tick **Unblock**, click OK, then extract it. `SHA256SUMS.txt` lists the zip's checksum.
"""


def changelog_section(version: str, changelog: str) -> str:
    """The body of '## [version]' in CHANGELOG.md ('' if missing)."""
    m = re.search(rf"^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## \[|\Z)", changelog, re.M | re.S)
    return m.group(1).strip() if m else ""


def release_notes(version: str) -> str:
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    body = changelog_section(version, changelog) or "See the [changelog](CHANGELOG.md)."
    return body + "\n" + FOOTER


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def update_scoop(version: str, zip_path: Path, manifest_path: Path = SCOOP_MANIFEST):
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    data["version"] = version
    arch = data["architecture"]["64bit"]
    arch["url"] = ZIP_URL.format(version=version)
    arch["hash"] = sha256(zip_path)
    manifest_path.write_text(json.dumps(data, indent=4, ensure_ascii=False) + "\n", encoding="utf-8")


def update_site(version: str, date=None, docs: Path = None):
    """Show the new version on the landing page: docs/version.json (read by the page)
    and the fallback numbers written into docs/index.html and docs/ja/index.html."""
    import datetime
    docs = docs or ROOT / "docs"
    date = date or datetime.datetime.now(datetime.UTC).date()
    url = f"https://github.com/PhyoeBlitz/music-downloader/releases/tag/v{version}"
    (docs / "version.json").write_text(json.dumps(
        {"version": version, "date": date.isoformat(), "url": url}, indent=4) + "\n", encoding="utf-8")
    month = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()[date.month - 1]  # not locale-dependent
    dates = {"index.html": f"{month} {date.day}, {date.year}",
             "ja/index.html": f"{date.year}年{date.month}月{date.day}日"}
    for name, shown in dates.items():
        page = docs / name
        html = page.read_text(encoding="utf-8")
        html = re.sub(r"(<[^>]*\bdata-version>)v[\d.]+", rf"\g<1>v{version}", html)
        html = re.sub(r'(data-version-link href=")[^"]*"', rf'\g<1>{url}"', html)
        html = re.sub(r"(<span data-version-date>)[^<]*", rf"\g<1>· {shown}", html)
        html = re.sub(r'("softwareVersion": ")[^"]*"', rf'\g<1>{version}"', html)
        page.write_text(html, encoding="utf-8")


def check_version(version: str):
    source = (ROOT / "music_downloader" / "download_music.py").read_text(encoding="utf-8")
    current = re.search(r'^__version__ = "([^"]+)"', source, re.M).group(1)
    if current != version:
        sys.exit(f"Tag says {version} but download_music.__version__ is {current}. Update __version__ first.")
    print(f"Version {version} OK")


def _tkdnd_notice() -> str:
    """tkdnd (inside tkinterdnd2) asks for its notice to be included verbatim in distributions."""
    import importlib.util
    spec = importlib.util.find_spec("tkinterdnd2")
    if not spec or not spec.origin:
        return ""
    for tcl in sorted(Path(spec.origin).parent.glob("tkdnd/win-x64/tkdnd.tcl")):
        lines, started = [], False
        for line in tcl.read_text(encoding="utf-8", errors="replace").splitlines():
            if "copyrighted by" in line:
                started = True
            if started:
                if not line.startswith("#"):
                    break
                lines.append(line.lstrip("#").strip())
        return "\n".join(lines).strip()
    return ""


def third_party_notices() -> str:
    import importlib.metadata as md
    parts = ["Music Downloader includes the following third-party software."]
    for name in BUNDLED:
        try:
            dist = md.distribution(name)
        except md.PackageNotFoundError:
            continue
        meta = dist.metadata
        license_name = meta.get("License-Expression") or meta.get("License") or ", ".join(
            c.split(" :: ")[-1] for c in meta.get_all("Classifier") or [] if c.startswith("License"))
        texts = [f.read_text(encoding="utf-8").strip() for f in dist.files or []
                 if "licen" in f.name.lower() and f.locate().exists()]
        header = f"{RULE}\n{name} {dist.version} ({license_name})\n{RULE}"
        parts.append(header + "\n" + ("\n\n".join(texts) or license_name))
    tkdnd = _tkdnd_notice()
    if tkdnd:
        parts.append(f"{RULE}\ntkdnd (bundled with tkinterdnd2)\n{RULE}\n{tkdnd}")
    parts.append(f"{RULE}\nPython and Tcl/Tk\n{RULE}\n"
                 "The exes contain the Python runtime (PSF License, https://docs.python.org/3/license.html)\n"
                 "and Tcl/Tk (BSD-style license, https://www.tcl.tk/software/tcltk/license.html).")
    return "\n\n".join(parts) + "\n"


if __name__ == "__main__":
    cmd, *rest = sys.argv[1:] or ["help"]
    if cmd == "notes" and len(rest) == 1:
        sys.stdout.reconfigure(encoding="utf-8")
        print(release_notes(rest[0]))
    elif cmd == "scoop" and len(rest) == 2:
        update_scoop(rest[0], Path(rest[1]))
    elif cmd == "check-version" and len(rest) == 1:
        check_version(rest[0])
    elif cmd == "site" and len(rest) == 1:
        update_site(rest[0])
    elif cmd == "notices" and len(rest) == 1:
        Path(rest[0]).write_text(third_party_notices(), encoding="utf-8")
    else:
        sys.exit(__doc__)
