"""download_song() with yt-dlp and ffmpeg replaced: which tags reach the file."""
import pytest

from music_downloader import download_music as dm

URL = "https://music.youtube.com/watch?v=oIYUdACvFz4"


@pytest.fixture
def fake(tmp_path, monkeypatch):
    written = {}
    song = tmp_path / "Danger (feat. Sai Sai Kham Leng).mp3"

    class FakeYDL:
        def __init__(self, opts):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def extract_info(self, url, download=True):
            song.write_bytes(b"audio")
            return {"artists": ["SNARE", "Sai Sai Kham Leng"], "artist": "SNARE, Sai Sai Kham Leng",
                    "requested_downloads": [{"filepath": str(song)}]}

    monkeypatch.setattr(dm.yt_dlp, "YoutubeDL", FakeYDL)
    monkeypatch.setattr(dm.time, "sleep", lambda s: None)
    monkeypatch.setattr(dm, "finalize_file", lambda path, info=None, tags=None: written.update(tags or {}))
    return written


def test_main_artist_becomes_album_artist(tmp_path, fake):
    assert dm.download_song(URL, tmp_path, artwork=False) == "downloaded"
    assert fake == {"album_artist": "SNARE"}


def test_artist_from_category_still_wins(tmp_path, fake):
    dm.download_song(URL, tmp_path, artwork=False, tags={"artist": "Rap", "album_artist": "Rap"})
    assert fake == {"artist": "Rap", "album_artist": "Rap"}


def test_song_by_link_is_named_after_the_song(tmp_path, monkeypatch):
    seen = {}

    class FakeYDL:
        def __init__(self, opts):
            seen.update(opts)

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def extract_info(self, url, download=True):
            return {}

    monkeypatch.setattr(dm.yt_dlp, "YoutubeDL", FakeYDL)
    monkeypatch.setattr(dm.time, "sleep", lambda s: None)
    dm.download_song(URL, tmp_path, title_only=True)
    assert seen["outtmpl"] == str(tmp_path.resolve()) + dm.os.sep + "%(track,title)s.%(ext)s"
    assert "postprocessor_args" not in seen  # no search code in the Comment tag
