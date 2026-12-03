import csv

from music_downloader import download_music as dm


class FakeYDL:
    """Stands in for yt_dlp.YoutubeDL with canned flat-extraction results."""
    pages = {}

    def __init__(self, opts):
        self.opts = opts

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def extract_info(self, url, download=False):
        return self.pages[url]


RELEASES = "https://www.youtube.com/@band/releases"
ALBUM = "https://www.youtube.com/playlist?list=OLAK5uy_album"
PAGES = {
    RELEASES: {"_type": "playlist", "title": "Band - Releases", "entries": [
        {"ie_key": "YoutubeTab", "url": ALBUM, "id": "OLAK5uy_album", "title": "First Album"},
    ]},
    ALBUM: {"_type": "playlist", "title": "First Album", "entries": [
        {"id": "B2lmOei7qfk", "title": "Band - Song One (Official Video)", "channel": "Band - Topic",
         "url": "https://music.youtube.com/watch?v=B2lmOei7qfk"},
        {"id": "-XlW-cyAdiw", "title": "Song Two [Audio]", "channel": "Band",
         "url": "https://music.youtube.com/watch?v=-XlW-cyAdiw"},
        None,
    ]},
}


def patch_ydl(monkeypatch):
    FakeYDL.pages = PAGES
    monkeypatch.setattr(dm.yt_dlp, "YoutubeDL", FakeYDL)
    monkeypatch.setattr(dm.time, "sleep", lambda s: None)


def test_playlist_rows_expands_albums_and_cleans_titles(monkeypatch):
    patch_ydl(monkeypatch)
    rows = dm.playlist_rows(RELEASES)
    assert rows == [
        ("Song One", "Band", "https://music.youtube.com/watch?v=B2lmOei7qfk"),
        ("Song Two", "Band", "https://music.youtube.com/watch?v=-XlW-cyAdiw"),
    ]
    assert {r[1] for r in dm.playlist_rows(ALBUM, category="Mix")} == {"Mix"}


def test_import_creates_then_appends_without_duplicates(tmp_path, monkeypatch):
    patch_ydl(monkeypatch)
    out = tmp_path / "list.csv"
    assert dm.import_playlists([ALBUM], out) == 2
    assert dm.import_playlists([ALBUM, RELEASES], out) == 0
    with open(out, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    assert [r["name"] for r in rows] == ["Song One", "Song Two"]
    # The result is a valid song list.
    assert [r.final_name for r in dm.read_csv_rows(out)] == ["01_Song One_0001", "02_Song Two_0002"]


def test_import_appends_to_existing_csv_with_other_headers(tmp_path, monkeypatch):
    patch_ydl(monkeypatch)
    out = tmp_path / "list.csv"
    out.write_text("曲名,カテゴリ,リンク,メモ\nOld,Band,https://music.youtube.com/watch?v=B2lmOei7qfk,keep\n",
                   encoding="utf-8-sig")
    assert dm.import_playlists([ALBUM], out) == 1
    with open(out, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    assert rows[0] == {"曲名": "Old", "カテゴリ": "Band",
                       "リンク": "https://music.youtube.com/watch?v=B2lmOei7qfk", "メモ": "keep"}
    assert rows[1]["曲名"] == "Song Two" and rows[1]["メモ"] == ""
    assert out.read_bytes().count(b"\xef\xbb\xbf") == 1  # no second BOM in the middle
