import io
import sys

import pytest

from music_downloader import download_music as dm


@pytest.mark.parametrize("url,expected", [
    ("https://music.youtube.com/watch?v=B2lmOei7qfk", "B2lmOei7qfk"),
    ("https://www.youtube.com/watch?list=PL1&v=-XlW-cyAdiw&t=3", "-XlW-cyAdiw"),
    ("https://youtu.be/dQw4w9WgXcQ?si=abc", "dQw4w9WgXcQ"),
    ("https://www.youtube.com/shorts/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
    ("https://example.com/song.mp3", None),
])
def test_video_id(url, expected):
    assert dm.video_id(url) == expected


@pytest.mark.parametrize("title,artist,expected", [
    ("Slipknot - Unsainted [OFFICIAL VIDEO]", "Slipknot", "Unsainted"),
    ("Slipknot - Insert Coin (Audio)", "Slipknot", "Insert Coin"),
    ("In the End (Official HD Music Video)", "Linkin Park", "In the End"),
    ("Linkin Park - Numb [Official Music Video] [4K UPGRADE]", "Linkin Park", "Numb"),
    ("Song Title (feat. Someone)", "", "Song Title (feat. Someone)"),
    ("Hurt (Live)", "", "Hurt (Live)"),
    ("Toxicity | Toxicity (Album)", "", "Toxicity"),
    ("ချစ်သူ (Official MV)", "", "ချစ်သူ"),
    ("(Official Video)", "", "(Official Video)"),
])
def test_clean_title(title, artist, expected):
    assert dm.clean_title(title, artist) == expected


@pytest.mark.parametrize("name,expected", [
    ("Slipknot - Topic", "Slipknot"),
    ("LinkinParkVEVO", "LinkinPark"),
    ("  Dope ", "Dope"),
])
def test_clean_artist(name, expected):
    assert dm.clean_artist(name) == expected


def test_split_links():
    assert dm.split_links(" a ; b,c\n\nd ") == ["a", "b", "c", "d"]
    assert dm.split_links("") == []


@pytest.mark.parametrize("message,needle", [
    ("Sign in to confirm your age. This video may be inappropriate", "sign-in"),
    ("Sign in to confirm you're not a bot", "rate-limiting"),
    ("HTTP Error 429: Too Many Requests", "rate-limiting"),
    ("[youtube] xxx: This video is unavailable", "no longer available"),
    ("Private video. Sign in if you've been granted access", "no longer available"),
    ("something else", ""),
])
def test_error_hint(message, needle):
    hint = dm.error_hint(message)
    if needle:
        assert needle in hint
    else:
        assert hint == ""


def test_parse_version():
    assert dm.parse_version("v2.1.0") == (2, 1, 0)
    assert dm.parse_version("2.0.10") > dm.parse_version("2.0.9")
    assert dm.parse_version("") == (0,)


def test_check_for_update(monkeypatch):
    monkeypatch.setattr(dm, "latest_release", lambda timeout=8: ("99.0.0", "https://example/r"))
    assert dm.check_for_update() == ("99.0.0", "https://example/r")
    monkeypatch.setattr(dm, "latest_release", lambda timeout=8: (dm.__version__, "https://example/r"))
    assert dm.check_for_update() is None


def test_tee_keeps_progress_lines_out_of_the_log():
    screen, log = io.StringIO(), io.StringIO()
    tee = dm.Tee(screen, log)
    tee.write("[1/2] first <- url\n")
    tee.write("[download]  42.0% of 3MiB\r[download]  99.0% of 3MiB\r")
    tee.write("[download] 100% of 3MiB in 00:00:01\n")
    tee.write("partial line")
    tee.write(" done\n")
    assert "42.0%" in screen.getvalue()
    assert log.getvalue() == "[1/2] first <- url\npartial line done\n"


def test_tee_without_a_console():
    # The windowed exe has no sys.stdout (None); logging must still work.
    log = io.StringIO()
    tee = dm.Tee(None, log)
    tee.write("hello\n")
    tee.flush()
    assert log.getvalue() == "hello\n" and not tee.isatty()


def test_log_to_file_restores_streams(tmp_path):
    before = sys.stdout
    log = tmp_path / "sub" / "run.log"
    with dm.log_to_file(log, "test"):
        print("hello log")
    assert sys.stdout is before
    text = log.read_text(encoding="utf-8")
    assert "Music Downloader" in text and "hello log" in text


def test_failed_report_written_and_removed(tmp_path):
    row = dm.Row("Slipknot", "https://music.youtube.com/watch?v=B2lmOei7qfk", "01_Duality_0001",
                 "0001", "Duality", 1)
    path = dm.write_failed_report(tmp_path, [(row, "Sign in to confirm your age")])
    assert path.exists()
    assert dm.count_failed(tmp_path) == 1
    text = path.read_text(encoding="utf-8-sig")
    assert text.splitlines()[0] == "name,category,link,error"
    assert "Duality,Slipknot," in text and "sign-in" in text
    assert dm.write_failed_report(tmp_path, []) is None
    assert not path.exists()
    assert dm.count_failed(tmp_path) == 0


@pytest.mark.parametrize("info,expected", [
    ({"artists": ["SNARE", "Sai Sai Kham Leng"], "artist": "SNARE, Sai Sai Kham Leng"}, "SNARE"),
    ({"artists": ["Tyler, The Creator"], "artist": "Tyler, The Creator"}, "Tyler, The Creator"),
    ({"artist": "Tyler, The Creator"}, "Tyler, The Creator"),  # no list: don't split on commas
    ({"artists": [], "artist": None}, ""),
    ({}, ""),
])
def test_main_artist(info, expected):
    assert dm.main_artist(info) == expected
