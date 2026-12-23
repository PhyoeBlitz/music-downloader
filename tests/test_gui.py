"""GUI logic that doesn't need a window: argument building, settings, CSV editing, translations."""
import queue

import pytest

tk = pytest.importorskip("tkinter")
from music_downloader import gui, i18n  # noqa: E402

BASE = {
    "csv": "list.csv", "out": "D:/Music", "numbering": True, "artwork": True, "workers": 2,
    "quality": "192", "format": "mp3", "csv_tags": True, "artist_tag": False,
    "cookie_mode": "none", "browser": "firefox", "cookie_file": "",
}


def test_build_args_download_defaults():
    assert gui.build_args(BASE, "download") == [
        "--csv", "list.csv", "--out", "D:/Music", "--workers", "2", "--format", "mp3", "--quality", "192"]


def test_build_args_options():
    v = dict(BASE, numbering=False, artwork=False, csv_tags=False, artist_tag=True, format="m4a",
             cookie_mode="browser", browser="edge")
    args = gui.build_args(v, "download")
    assert "--quality" not in args  # ignored for m4a
    for flag in ("--no-numbering", "--no-artwork", "--youtube-tags", "--artist-from-category"):
        assert flag in args
    assert args[-2:] == ["--cookies-from-browser", "edge"]


def test_build_args_other_modes():
    v = dict(BASE, format="m4a", cookie_mode="file", cookie_file="c.txt")
    assert gui.build_args(v, "artwork")[-4:] == ["--format", "m4a", "--cookies", "c.txt"]
    assert gui.build_args(v, "rename-plain")[4:] == ["--rename", "plain", "--format", "m4a"]
    assert gui.build_args(v, "rename-numbered")[4:] == ["--rename", "numbered", "--format", "m4a"]


def test_built_args_are_accepted_by_the_cli():
    parser = gui.dm.build_parser()
    for mode in ("download", "artwork", "rename-plain", "rename-numbered"):
        parser.parse_args(gui.build_args(dict(BASE, format="m4a", artist_tag=True), mode))
    parser.parse_args(gui.import_args(["https://a", "https://b"], "x.csv", "Mix", BASE))
    parser.parse_args(gui.song_args(["https://youtu.be/B2lmOei7qfk"], "Mix", BASE))


def test_song_args():
    url = "https://music.youtube.com/watch?v=B2lmOei7qfk"
    assert gui.song_args([url], "", BASE) == ["--url", url, "--out", "D:/Music", "--format", "mp3",
                                              "--quality", "192"]
    v = dict(BASE, format="m4a", artwork=False, cookie_mode="browser")
    assert gui.song_args([url], "Mix", v) == ["--url", url, "--out", "D:/Music", "--format", "m4a",
                                              "--category", "Mix", "--no-artwork",
                                              "--cookies-from-browser", "firefox"]


def test_import_args_and_url_parsing():
    assert gui.parse_urls("  https://a\nnot-a-url https://b ") == ["https://a", "https://b"]
    assert gui.import_args(["https://a"], "x.csv", "", BASE) == ["--from-playlist", "https://a", "--csv", "x.csv"]
    assert gui.import_args(["https://a"], "x.csv", "Mix", dict(BASE, cookie_mode="browser"))[-4:] == [
        "--category", "Mix", "--cookies-from-browser", "firefox"]


def test_queue_writer_splits_lines_and_progress():
    q = queue.Queue()
    w = gui.QueueWriter(q)
    w.write("[download]  10%\r[1/2] done\nhalf")
    w.write(" line\n")
    items = []
    while not q.empty():
        items.append(q.get())
    assert items == [("status", "[download]  10%"), ("log", "[1/2] done"), ("log", "half line")]


def test_settings_round_trip(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    assert gui.load_settings() == gui.DEFAULTS
    gui.save_settings(dict(gui.DEFAULTS, out="D:/Music", workers=3, unknown="x"))
    loaded = gui.load_settings()
    assert loaded["out"] == "D:/Music" and loaded["workers"] == 3 and "unknown" not in loaded
    gui.settings_path().write_text("{broken", encoding="utf-8")
    assert gui.load_settings() == gui.DEFAULTS
    gui.save_settings(dict(gui.DEFAULTS, workers="three"))  # wrong type is ignored
    assert gui.load_settings()["workers"] == 2


def test_song_list_read_write_keeps_extra_columns(tmp_path):
    path = tmp_path / "list.csv"
    path.write_text("曲名,リンク,メモ\nA,https://music.youtube.com/watch?v=B2lmOei7qfk,note\n", encoding="utf-8-sig")
    fieldnames, cols, rows = gui.read_song_list(path)
    assert cols == {"name": "曲名", "category": "category", "link": "リンク"}
    assert fieldnames == ["曲名", "リンク", "メモ", "category"]
    rows[0]["category"] = "Band"
    rows.append({"曲名": "B", "リンク": "https://music.youtube.com/watch?v=-XlW-cyAdiw", "category": "Band"})
    gui.write_song_list(path, fieldnames, rows)
    rows2 = [(r.title, r.category) for r in gui.dm.read_csv_rows(path)]
    assert rows2 == [("A", "Band"), ("B", "Band")]
    assert "note" in path.read_text(encoding="utf-8-sig")


def test_every_language_has_every_key_and_placeholder():
    import re
    english = i18n.STRINGS["en"]
    for lang, strings in i18n.STRINGS.items():
        assert lang in i18n.LANGUAGES
        assert set(strings) == set(english), lang
        for key, text in strings.items():
            assert set(re.findall(r"{\w+}", text)) == set(re.findall(r"{\w+}", english[key])), (lang, key)


def test_translator_falls_back_to_english():
    t = i18n.Translator("xx")
    assert t.lang == "en"
    assert t("retry", n=3) == "↻  Retry failed (3)"
    assert i18n.Translator("ja")("progress", i=1, n=2) == "2 曲中 1 曲完了"
    assert t("no-such-key") == "no-such-key"


def test_window_uses_the_logo():
    try:
        root = gui.tk.Tk()
    except gui.tk.TclError:
        pytest.skip("no display")
    try:
        assert gui.asset_path("icon.png").exists()
        root.iconbitmap(default=str(gui.asset_path("icon.ico")))
        logo = gui.tk.PhotoImage(file=str(gui.asset_path("icon.png")))
        assert (logo.width(), logo.height()) == (256, 256)
    finally:
        root.destroy()


def test_song_link_box_downloads_without_a_list(monkeypatch):
    import sys
    monkeypatch.setattr(sys, "stdout", sys.stdout)  # the window sends output to its log box
    monkeypatch.setattr(sys, "stderr", sys.stderr)
    monkeypatch.setattr(gui, "load_settings", lambda: dict(gui.DEFAULTS, out="D:/Music", language="en",
                                                           check_updates=False))
    monkeypatch.setattr(gui, "save_settings", lambda data: None)
    warnings = []
    monkeypatch.setattr(gui.messagebox, "showwarning", lambda *a, **k: warnings.append(a[1]))
    try:
        app = gui.App()
    except gui.tk.TclError:
        pytest.skip("no display")
    try:
        jobs = []
        app.run_job = lambda argv, title, after=None: jobs.append(argv)
        url = "https://music.youtube.com/watch?v=B2lmOei7qfk"
        app.song_var.set(f"  {url}  ")
        app._start_song()
        assert jobs == [["--url", url, "--out", "D:/Music", "--format", "mp3", "--quality", "192"]]
        app.song_var.set("https://music.youtube.com/playlist?list=OLAK5uy_abc")
        app._start_song()
        assert len(jobs) == 1 and "Import playlist" in warnings[-1]
    finally:
        app.destroy()
