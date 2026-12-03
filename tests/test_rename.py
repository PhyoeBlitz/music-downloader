from music_downloader import download_music as dm

URL1 = "https://music.youtube.com/watch?v=B2lmOei7qfk"
URL2 = "https://music.youtube.com/watch?v=-XlW-cyAdiw"


def make_list(write_csv):
    return write_csv("name,category,link", f"Duality,Slipknot,{URL1}", f",Slipknot,{URL2}")


def test_rename_to_plain_and_back(tmp_path, write_csv):
    csv_path = make_list(write_csv)
    folder = tmp_path / "out" / "Slipknot"
    folder.mkdir(parents=True)
    (folder / "01_Duality_0001.mp3").write_bytes(b"a")
    (folder / "Psychosocial [-XlW-cyAdiw]_0002.mp3").write_bytes(b"b")

    dm.rename_files(csv_path, tmp_path / "out", to_numbered=False, ext="mp3", dry_run=True)
    assert (folder / "01_Duality_0001.mp3").exists()  # dry run changes nothing

    dm.rename_files(csv_path, tmp_path / "out", to_numbered=False, ext="mp3")
    assert sorted(p.name for p in folder.iterdir()) == ["Duality.mp3", "Psychosocial [-XlW-cyAdiw].mp3"]

    dm.rename_files(csv_path, tmp_path / "out", to_numbered=True, ext="mp3")
    assert sorted(p.name for p in folder.iterdir()) == [
        "01_Duality_0001.mp3", "Psychosocial [-XlW-cyAdiw]_0002.mp3"]


def test_rename_never_overwrites(tmp_path, write_csv, capsys):
    csv_path = make_list(write_csv)
    folder = tmp_path / "out" / "Slipknot"
    folder.mkdir(parents=True)
    (folder / "01_Duality_0001.mp3").write_bytes(b"numbered")
    (folder / "Duality.mp3").write_bytes(b"plain")
    dm.rename_files(csv_path, tmp_path / "out", to_numbered=False, ext="mp3")
    assert (folder / "Duality.mp3").read_bytes() == b"plain"
    assert (folder / "01_Duality_0001.mp3").exists()
    assert "SKIP" in capsys.readouterr().out


def test_find_downloaded_file(tmp_path):
    (tmp_path / "Duality.m4a").write_bytes(b"x")
    (tmp_path / "Some Title [-XlW-cyAdiw]_0002.m4a").write_bytes(b"x")
    found = dm.find_downloaded_file(tmp_path, "01_Duality_0001", "Duality", URL1, "0001", "m4a")
    assert found.name == "Duality.m4a"
    assert dm.find_downloaded_file(tmp_path, None, None, URL2, "0002", "m4a").name.endswith("_0002.m4a")
    assert dm.find_downloaded_file(tmp_path, "x", "y", URL1, "0009", "m4a") is None
