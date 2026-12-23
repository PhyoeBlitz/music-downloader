import pytest

from music_downloader import download_music as dm

GOOD = "https://music.youtube.com/watch?v=B2lmOei7qfk"


def run(*argv):
    with pytest.raises(SystemExit) as e:
        dm.main(list(argv))
    return e.value.code


def test_version(capsys):
    assert run("--version") == 0
    assert dm.__version__ in capsys.readouterr().out


def test_csv_is_required():
    assert run() == 2


@pytest.mark.parametrize("argv", [
    ["--csv", "x.csv", "--dry-run"],
    ["--csv", "x.csv", "--rename", "plain", "--add-artwork"],
    ["--csv", "x.csv", "--category", "Mix"],
    ["--csv", "x.csv", "--workers", "0"],
    ["--csv", "x.csv", "--format", "flac"],
    ["--csv", "x.csv", "--cookies", "a.txt", "--cookies-from-browser", "firefox"],
])
def test_invalid_combinations(argv):
    assert run(*argv) == 2


def test_missing_csv_file(tmp_path):
    assert "not found" in str(run("--csv", str(tmp_path / "nope.csv")))


def test_rename_runs_without_ffmpeg(tmp_path, write_csv, monkeypatch):
    monkeypatch.setattr(dm, "tool_path", lambda name: None)
    csv_path = write_csv("name,category,link", f"A,B,{GOOD}")
    dm.main(["--csv", str(csv_path), "--out", str(tmp_path / "out"), "--rename", "plain", "--no-log"])


def test_download_needs_ffmpeg(tmp_path, write_csv, monkeypatch):
    monkeypatch.setattr(dm, "tool_path", lambda name: None)
    csv_path = write_csv("name,category,link", f"A,B,{GOOD}")
    assert "ffmpeg" in str(run("--csv", str(csv_path), "--out", str(tmp_path)))


def test_full_run_with_fake_downloads(tmp_path, write_csv, monkeypatch):
    """main() end to end with download_song replaced: summary, skip count, failed.csv, log."""
    csv_path = write_csv("name,category,link",
                         f"Good,Band,{GOOD}",
                         "Done,Band,https://music.youtube.com/watch?v=-XlW-cyAdiw",
                         "Bad,Band,https://music.youtube.com/watch?v=dQw4w9WgXcQ")
    calls = []

    def fake_download(url, out_dir, *args):
        calls.append((url, args))
        if url.endswith("dQw4w9WgXcQ"):
            raise RuntimeError("ERROR: Sign in to confirm your age")
        return "skipped" if url.endswith("-XlW-cyAdiw") else "downloaded"

    monkeypatch.setattr(dm, "download_song", fake_download)
    monkeypatch.setattr(dm, "tool_path", lambda name: "ffmpeg")
    out = tmp_path / "out"
    dm.main(["--csv", str(csv_path), "--out", str(out), "--js-runtime", "none", "--artist-from-category"])

    assert len(calls) == 3
    tags = {url[-11:]: args[-1] for url, args in calls}
    assert tags["B2lmOei7qfk"] == {"title": "Good", "track": "1", "artist": "Band", "album_artist": "Band"}
    assert dm.count_failed(out) == 1
    log = (out / dm.LOG_NAME).read_text(encoding="utf-8")
    assert "Downloaded: 1. Already downloaded: 1. Failed: 1." in log
    assert "Tip: age-restricted" in log


def test_youtube_tags_option(tmp_path, write_csv, monkeypatch):
    csv_path = write_csv("name,category,link", f"Good,Band,{GOOD}")
    seen = []
    monkeypatch.setattr(dm, "download_song", lambda url, out_dir, *args: seen.append(args[-1]) or "downloaded")
    monkeypatch.setattr(dm, "tool_path", lambda name: "ffmpeg")
    dm.main(["--csv", str(csv_path), "--out", str(tmp_path), "--js-runtime", "none", "--youtube-tags", "--no-log"])
    assert seen == [{}]


@pytest.mark.parametrize("argv", [
    ["--url", GOOD, "--csv", "x.csv"],
    ["--url", GOOD, "--add-artwork"],
    ["--url", "https://example.com/watch?v=B2lmOei7qfk"],
    ["--url", "https://music.youtube.com/playlist?list=OLAK5uy_abc"],
])
def test_url_mode_rejects(argv):
    assert run(*argv) == 2


def test_url_mode_downloads_without_a_csv(tmp_path, monkeypatch, capsys):
    """--url: one song straight from its link, named after the song, failed.csv left alone."""
    calls = []

    def fake_download(url, out_dir, *args, **kwargs):
        calls.append((url, out_dir, args, kwargs))
        return "downloaded"

    monkeypatch.setattr(dm, "download_song", fake_download)
    monkeypatch.setattr(dm, "tool_path", lambda name: "ffmpeg")
    out = tmp_path / "out"
    out.mkdir()
    (out / dm.FAILED_NAME).write_text("name,category,link,error\nx,y,z,e\n", encoding="utf-8")
    dm.main(["--url", GOOD, "--out", str(out), "--category", "Slipknot", "--js-runtime", "none", "--no-log"])

    [(url, out_dir, args, kwargs)] = calls
    assert url == GOOD and out_dir == out / "Slipknot"
    song_name, numbering, tags = args[2], args[6], args[-1]
    assert song_name is None and numbering is False and tags == {}
    assert kwargs == {"title_only": True}
    assert dm.count_failed(out) == 1  # the song list's failed.csv is untouched
    assert f"[1/1] [Slipknot] (video title) <- {GOOD}" in capsys.readouterr().out
