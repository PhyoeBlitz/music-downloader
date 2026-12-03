"""Bump yt-dlp / yt-dlp-ejs to their newest versions and prepare a patch release.

Used by .github/workflows/update-ytdlp.yml. When PyPI has a newer version than
the one pinned in requirements.txt, this script:
  - updates the pins in requirements.txt,
  - raises the minimum versions in pyproject.toml to match (so `pip install --upgrade` gets them),
  - bumps the patch number of __version__ in music_downloader/download_music.py (2.0.0 -> 2.0.1),
  - adds an entry at the top of CHANGELOG.md,
and prints the new version (also written to $GITHUB_OUTPUT as new_version=...).
Prints nothing and changes nothing when everything is up to date.

Usage: python packaging/update_ytdlp.py [--dry-run]
"""

import datetime
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGES = ["yt-dlp", "yt-dlp-ejs"]


def latest_on_pypi(package: str) -> str:
    with urllib.request.urlopen(f"https://pypi.org/pypi/{package}/json", timeout=30) as resp:
        return json.load(resp)["info"]["version"]


def pinned(requirements: str, package: str):
    m = re.search(rf"^{re.escape(package)}==(\S+)", requirements, re.M)
    return m.group(1) if m else None


def bump_patch(version: str) -> str:
    parts = [int(p) for p in version.split(".")]
    parts += [0] * (3 - len(parts))
    parts[2] += 1
    return ".".join(map(str, parts[:3]))


def main(dry_run: bool = False, latest=latest_on_pypi):
    req_path = ROOT / "requirements.txt"
    requirements = req_path.read_text(encoding="utf-8")
    changes = []
    for package in PACKAGES:
        current, newest = pinned(requirements, package), latest(package)
        if current and newest != current:
            changes.append((package, current, newest))
            requirements = re.sub(rf"^{re.escape(package)}==\S+", f"{package}=={newest}", requirements, flags=re.M)
    if not changes:
        return None

    dm_path = ROOT / "music_downloader" / "download_music.py"
    pyproject_path = ROOT / "pyproject.toml"
    pyproject = pyproject_path.read_text(encoding="utf-8")
    for package, _old, new in changes:
        pyproject = re.sub(rf'"{re.escape(package)}>=[^"]*"', f'"{package}>={new}"', pyproject)
    source = dm_path.read_text(encoding="utf-8")
    old_version = re.search(r'^__version__ = "([^"]+)"', source, re.M).group(1)
    new_version = bump_patch(old_version)

    if not dry_run:
        req_path.write_text(requirements, encoding="utf-8")
        pyproject_path.write_text(pyproject, encoding="utf-8")
        dm_path.write_text(source.replace(f'__version__ = "{old_version}"', f'__version__ = "{new_version}"', 1),
                           encoding="utf-8")
        changelog = ROOT / "CHANGELOG.md"
        text = changelog.read_text(encoding="utf-8")
        today = datetime.date.today().isoformat()
        lines = "\n".join(f"- Update {p} from {old} to {new}." for p, old, new in changes)
        # Changes already merged on main but not released yet ship in this release too.
        pending = ""
        m = re.search(r"^## \[Unreleased\][^\n]*\n(.*?)(?=^## \[|\Z)", text, re.M | re.S)
        if m:
            pending = m.group(1).strip() + "\n\n"
            text = text[: m.start()] + text[m.end():]
        entry = (f"## [{new_version}] - {today}\n\n{pending}"
                 f"Automatic update so downloads keep working after YouTube changes.\n\n{lines}\n\n")
        marker = text.find("\n## [")
        text = text[: marker + 1] + entry + text[marker + 1:] if marker >= 0 else text + "\n" + entry
        changelog.write_text(text, encoding="utf-8")

    print(new_version)
    for p, old, new in changes:
        print(f"  {p}: {old} -> {new}", file=sys.stderr)
    if os.environ.get("GITHUB_OUTPUT") and not dry_run:
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"new_version={new_version}\n")
    return new_version


if __name__ == "__main__":
    main(dry_run="--dry-run" in sys.argv)
