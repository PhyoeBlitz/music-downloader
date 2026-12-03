import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from music_downloader import download_music as dm  # noqa: E402


@pytest.fixture(autouse=True)
def _reset_stop():
    dm.STOP.clear()
    yield
    dm.STOP.clear()


@pytest.fixture
def write_csv(tmp_path):
    """write_csv("name,category,link", "A,Cat,https://...") -> path"""
    def _write(*lines, name="songs.csv", bom=False):
        path = tmp_path / name
        path.write_text("\n".join(lines) + "\n", encoding="utf-8-sig" if bom else "utf-8")
        return path
    return _write
