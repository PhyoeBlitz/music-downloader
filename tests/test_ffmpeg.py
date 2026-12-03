"""Tests that run the real ffmpeg (skipped when it isn't installed)."""
import json
import subprocess

import pytest

from music_downloader import download_music as dm

pytestmark = pytest.mark.skipif(not (dm.tool_path("ffmpeg") and dm.tool_path("ffprobe")),
                                reason="ffmpeg/ffprobe not installed")


def ffmpeg(*args):
    subprocess.run([dm.tool_path("ffmpeg"), "-v", "error", "-y", *args], check=True)


def probe(path):
    out = subprocess.run([dm.tool_path("ffprobe"), "-v", "error", "-show_entries",
                          "format_tags:stream=codec_name,width,height:stream_disposition=attached_pic",
                          "-of", "json", str(path)], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def tags_of(path):
    return {k.lower(): v for k, v in probe(path)["format"].get("tags", {}).items()}


@pytest.fixture
def thumbnail(tmp_path):
    path = tmp_path / "thumb.jpg"
    ffmpeg("-f", "lavfi", "-i", "testsrc=s=640x360:d=1", "-frames:v", "1", str(path))
    return path


@pytest.mark.parametrize("ext,codec", [("mp3", "libmp3lame"), ("m4a", "aac")])
def test_cover_is_square_and_tags_are_written(tmp_path, thumbnail, ext, codec):
    audio = tmp_path / f"song.{ext}"
    ffmpeg("-f", "lavfi", "-i", "sine=d=1", "-c:a", codec, str(audio))
    assert not dm.has_artwork(audio)

    dm.finalize_file(audio, tags={"title": "Duality", "track": "3", "artist": "Slipknot, Guest",
                                 "album_artist": "Slipknot"}, thumbnail=thumbnail)
    cover = [s for s in probe(audio)["streams"] if s["disposition"]["attached_pic"]]
    assert cover and cover[0]["width"] == cover[0]["height"] == 360
    tags = tags_of(audio)
    assert tags["title"] == "Duality" and tags["artist"] == "Slipknot, Guest" and tags["album_artist"] == "Slipknot" and tags["track"].startswith("3")

    # A tags-only pass keeps the existing cover.
    dm.finalize_file(audio, tags={"title": "Changed"})
    assert dm.has_artwork(audio)
    assert tags_of(audio)["title"] == "Changed"
